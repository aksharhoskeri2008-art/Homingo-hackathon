import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import re
from typing import Any, AsyncIterator, Callable
from urllib.parse import quote
import uuid

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.applications import router as applications_router
from app.api.v1.assist import router as assist_router
from app.api.v1.auth import router as auth_router
from app.api.v1.calls import router as calls_router
from app.api.v1.demo import router as demo_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.healthcare import router as healthcare_router
from app.api.v1.officer import auth_router as officer_auth_router, router as officer_router
from app.api.v1.schemes import router as schemes_router
from app.api.v1.voice import router as voice_router
from app.api.v1.voice_ws import router as voice_ws_router
from app.web.routes import router as web_router
from app.core.config import get_settings, validate_production_startup
from app.core.logging import get_request_id, set_request_id, setup_logging
from app.core.site_access import (
    COOKIE_NAME,
    is_exempt_from_site_access,
    is_valid_site_access_cookie,
    router as site_access_router,
)
from app.db.seed import seed_database
import app.db.session as db_session
from app.db.session import engine
from app.models.entities import Citizen, HealthcareFacility
from app.services.background import shutdown_background_tasks, wait_for_background_tasks
from app.services.call_logger import respawn_pending_summaries
from app.services.call_sweeper import start_call_sweeper, stop_call_sweeper
from app.services.healthcare_slots import ensure_future_slots
from app.services.rule_engine import UserInputValidationError

setup_logging()
logger = logging.getLogger(__name__)
settings = get_settings()

_REQUEST_ID_REGEX = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_JSON_BODY_BYTES = 1024 * 1024  # 1 MB


def _derive_error_code(status_code: int) -> str:
    status_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        409: "CONFLICT",
        413: "CONTENT_TOO_LARGE",
        415: "UNSUPPORTED_MEDIA_TYPE",
        422: "UNPROCESSABLE",
        429: "RATE_LIMITED",
        500: "INTERNAL",
        501: "NOT_IMPLEMENTED",
        503: "SERVICE_UNAVAILABLE",
    }
    return status_map.get(status_code, "ERROR")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    current_settings = get_settings()
    validate_production_startup(current_settings)
    logger.info(
        "GovAI Platform started [env=%s, demo_mode=%s, mock_voice=%s, gemini_model=%s, rate_limit=%s, docs=%s]",
        "production" if not current_settings.DEMO_MODE else "demo",
        current_settings.DEMO_MODE,
        current_settings.MOCK_VOICE,
        current_settings.GEMINI_MODEL,
        current_settings.RATE_LIMIT_ENABLED,
        current_settings.docs_enabled,
    )
    print("[startup] DB init starting...", flush=True)
    try:
        await asyncio.wait_for(db_session.init_db(), timeout=15.0)
        print("[startup] DB init done", flush=True)
    except Exception as exc:
        logger.exception("Startup DB init failed or timed out: %s", exc)
        print(f"[startup] DB init warning: {exc}", flush=True)

    seeded_now = False
    if current_settings.seed_on_start_enabled:
        print("[startup] Seed starting...", flush=True)
        try:
            needs_seed = False
            async with db_session.async_session_maker() as session:
                citizen_count = await asyncio.wait_for(
                    session.scalar(select(func.count(Citizen.id))),
                    timeout=5.0,
                )
                facility_count = await asyncio.wait_for(
                    session.scalar(select(func.count(HealthcareFacility.id))),
                    timeout=5.0,
                )
                needs_seed = (not citizen_count) or (not facility_count)

            if needs_seed:
                logger.info(
                    "SEED_ON_START: Database needs initial seed (citizens=%s, facilities=%s). Running idempotent seed...",
                    citizen_count,
                    facility_count,
                )
                await asyncio.wait_for(seed_database(), timeout=15.0)
                seeded_now = True
                logger.info("SEED_ON_START: Database successfully seeded with citizens, documents, and facilities.")
                print("[startup] Seed done (seeded fresh database)", flush=True)
            else:
                logger.info(
                    "SEED_ON_START: Database already populated (%d citizens, %d facilities present). Skipping initial seed.",
                    citizen_count,
                    facility_count,
                )
                print("[startup] Seed done (already populated)", flush=True)
        except Exception as exc:
            logger.exception("SEED_ON_START failed or timed out (continuing startup): %s", exc)
            print(f"[startup] Seed warning (continuing): {exc}", flush=True)
    else:
        print("[startup] Seed skipped (SEED_ON_START disabled)", flush=True)

    if not seeded_now:
        try:
            async with db_session.async_session_maker() as session:
                await asyncio.wait_for(ensure_future_slots(session), timeout=10.0)
        except Exception as exc:
            logger.warning("Startup ensure_future_slots failed or timed out: %s", exc)

    start_call_sweeper()
    try:
        await asyncio.wait_for(respawn_pending_summaries(), timeout=5.0)
    except Exception as exc:
        logger.warning("Startup respawn_pending_summaries failed or timed out: %s", exc)

    print("[startup] Lifespan startup complete; yielding to Uvicorn", flush=True)
    try:
        yield
    finally:
        await stop_call_sweeper()
        await wait_for_background_tasks(timeout=3.0)
        await shutdown_background_tasks()
        active_engine = getattr(db_session, "engine", engine)
        await active_engine.dispose()


app = FastAPI(
    title="GovAI Voice Platform",
    version="1.0.0",
    description="Deterministic and voice-first government services platform for welfare, scholarships, shops, and healthcare.",
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)


@app.middleware("http")
async def security_and_limits_middleware(request: Request, call_next: Callable[[Request], Any]) -> Response:
    # 0. Site Access Code gating
    cfg = get_settings()
    if cfg.SITE_ACCESS_CODE and cfg.SITE_ACCESS_CODE.strip():
        if not is_exempt_from_site_access(request.url.path):
            cookie_val = request.cookies.get(COOKIE_NAME)
            if not is_valid_site_access_cookie(cookie_val, cfg):
                if request.method == "GET" and not request.url.path.startswith("/api/"):
                    full_path = request.url.path
                    if request.url.query:
                        full_path = f"{full_path}?{request.url.query}"
                    return RedirectResponse(
                        url=f"/access?next={quote(full_path)}",
                        status_code=302,
                    )
                req_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
                return JSONResponse(
                    status_code=401,
                    content={
                        "detail": "site access required",
                        "error": {
                            "code": "SITE_ACCESS_REQUIRED",
                            "message": "site access required",
                            "request_id": req_id,
                            "details": None,
                        },
                    },
                    headers={"X-Request-ID": req_id},
                )

    # 1. Dynamic docs gating
    if request.url.path in ("/docs", "/redoc", "/openapi.json"):
        if not get_settings().docs_enabled:
            req_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
            return JSONResponse(
                status_code=404,
                content={
                    "detail": "Not Found",
                    "error": {
                        "code": "NOT_FOUND",
                        "message": "API documentation is disabled",
                        "request_id": req_id,
                        "details": None,
                    },
                },
                headers={"X-Request-ID": req_id},
            )

    # 2. JSON Body Size Limit (1 MB)
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_JSON_BODY_BYTES:
            req_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
            return JSONResponse(
                status_code=413,
                content={
                    "detail": "Request body exceeds maximum allowed size of 1MB",
                    "error": {
                        "code": "CONTENT_TOO_LARGE",
                        "message": "Request body exceeds maximum allowed size of 1MB",
                        "request_id": req_id,
                        "details": None,
                    },
                },
                headers={"X-Request-ID": req_id},
            )
        body = await request.body()
        if len(body) > MAX_JSON_BODY_BYTES:
            req_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
            return JSONResponse(
                status_code=413,
                content={
                    "detail": "Request body exceeds maximum allowed size of 1MB",
                    "error": {
                        "code": "CONTENT_TOO_LARGE",
                        "message": "Request body exceeds maximum allowed size of 1MB",
                        "request_id": req_id,
                        "details": None,
                    },
                },
                headers={"X-Request-ID": req_id},
            )

    response = await call_next(request)

    # 3. Security Headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"

    path = request.url.path
    resp_content_type = response.headers.get("content-type", "").lower()

    if "text/html" in resp_content_type:
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self' ws: wss:; "
            "media-src 'self' blob: data:; "
            "frame-ancestors 'none';"
        )
    elif path.startswith("/api/") or path in ("/health", "/health/ready"):
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"

    return response


@app.middleware("http")
async def request_id_middleware(request: Request, call_next: Callable[[Request], Any]) -> Response:
    incoming = request.headers.get("x-request-id")
    if incoming and _REQUEST_ID_REGEX.match(incoming):
        request_id = incoming
    else:
        request_id = f"req-{uuid.uuid4().hex[:16]}"

    request.state.request_id = request_id
    set_request_id(request_id)
    try:
        response = await call_next(request)
    except Exception as exc:
        logger.exception("Unhandled server error: %s", exc)
        content = {
            "detail": "Internal server error",
            "error": {
                "code": "INTERNAL",
                "message": "Internal server error",
                "request_id": request_id,
                "details": None,
            },
        }
        return JSONResponse(status_code=500, content=content, headers={"X-Request-ID": request_id})

    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(HTTPException)
@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException | StarletteHTTPException) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
    if isinstance(exc.detail, dict):
        code = exc.detail.get("code") or _derive_error_code(exc.status_code)
        message = exc.detail.get("message") or exc.detail.get("detail") or "Error"
        content = {
            "detail": exc.detail.get("message") or exc.detail.get("detail") or "Error",
            **exc.detail,
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "details": exc.detail,
            },
        }
    else:
        code = _derive_error_code(exc.status_code)
        message = str(exc.detail) if exc.detail is not None else "Error"
        content = {
            "detail": exc.detail,
            "error": {
                "code": code,
                "message": message,
                "request_id": request_id,
                "details": None,
            },
        }
    headers = dict(getattr(exc, "headers", None) or {})
    headers["X-Request-ID"] = request_id
    return JSONResponse(status_code=exc.status_code, content=content, headers=headers)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
    details = []
    for err in exc.errors():
        loc = err.get("loc", ())
        field_parts = [str(x) for x in loc if x not in ("body", "query", "path", "header")]
        field_name = ".".join(field_parts) if field_parts else (str(loc[-1]) if loc else "body")
        details.append({
            "field": field_name,
            "message": err.get("msg", "Invalid value"),
        })
    content = {
        "detail": jsonable_encoder(exc.errors()),
        "error": {
            "code": "UNPROCESSABLE",
            "message": "Request validation failed",
            "request_id": request_id,
            "details": details,
        },
    }
    return JSONResponse(status_code=422, content=content, headers={"X-Request-ID": request_id})


@app.exception_handler(UserInputValidationError)
async def user_input_validation_exception_handler(request: Request, exc: UserInputValidationError) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
    content = {
        "detail": exc.message,
        "field": exc.field,
        "message": exc.message,
        "error": {
            "code": "UNPROCESSABLE",
            "message": exc.message,
            "request_id": request_id,
            "details": [{"field": exc.field, "message": exc.message}],
        },
    }
    return JSONResponse(status_code=422, content=content, headers={"X-Request-ID": request_id})


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None) or get_request_id() or f"req-{uuid.uuid4().hex[:16]}"
    logger.error("Unhandled internal error [request_id=%s]: %s", request_id, exc, exc_info=True)
    content = {
        "detail": "Internal Server Error",
        "error": {
            "code": "INTERNAL",
            "message": "An internal server error occurred.",
            "request_id": request_id,
            "details": None,
        },
    }
    return JSONResponse(status_code=500, content=content, headers={"X-Request-ID": request_id})


# Explicit CORS origins from settings; no wildcard when allow_credentials=True
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(officer_auth_router)
app.include_router(documents_router)
app.include_router(schemes_router)
app.include_router(applications_router)
app.include_router(officer_router)
app.include_router(health_router)
app.include_router(healthcare_router)
app.include_router(assist_router)
app.include_router(calls_router)
app.include_router(voice_router)
app.include_router(voice_ws_router)
app.include_router(demo_router)
app.include_router(web_router)
app.include_router(site_access_router)

# Mount web static assets if SERVE_WEB_UI is True
WEB_STATIC_DIR = Path(__file__).resolve().parent / "web" / "static"
if settings.SERVE_WEB_UI:
    WEB_STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/assets", StaticFiles(directory=str(WEB_STATIC_DIR)), name="assets")

# Mount legacy demo UI static assets if SERVE_DEMO_UI is True
STATIC_DIR = Path(__file__).resolve().parent / "static"
if settings.SERVE_DEMO_UI:
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")


@app.get("/demo-ui", include_in_schema=False)
async def serve_demo_ui() -> Response:
    current_settings = get_settings()
    if not current_settings.DEMO_MODE or not current_settings.SERVE_DEMO_UI:
        raise HTTPException(status_code=404, detail="Demo UI is disabled")
    index_file = STATIC_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return JSONResponse(status_code=404, content={"detail": "Index page not found"})


print("[startup] app.main import complete", flush=True)
