import os
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.applications import router as applications_router
from app.api.v1.assist import router as assist_router
from app.api.v1.auth import router as auth_router
from app.api.v1.calls import router as calls_router
from app.api.v1.demo import router as demo_router
from app.api.v1.documents import router as documents_router
from app.api.v1.health import router as health_router
from app.api.v1.officer import router as officer_router
from app.api.v1.schemes import router as schemes_router
from app.api.v1.voice import router as voice_router
from app.api.v1.voice_ws import router as voice_ws_router
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import init_db
from app.services.background import shutdown_background_tasks
from app.services.call_sweeper import start_call_sweeper, stop_call_sweeper
from app.services.rule_engine import UserInputValidationError

setup_logging()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_db()
    start_call_sweeper()
    try:
        yield
    finally:
        await stop_call_sweeper()
        await shutdown_background_tasks()


app = FastAPI(
    title="GovAI Voice Platform",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        content = {
            "detail": exc.detail.get("message") or exc.detail.get("detail") or "Error",
            **exc.detail,
        }
        return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)


@app.exception_handler(UserInputValidationError)
async def user_input_validation_exception_handler(request: Request, exc: UserInputValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": exc.message, "field": exc.field, "message": exc.message},
    )

# Explicit CORS origins from settings; no wildcard when allow_credentials=True
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(documents_router)
app.include_router(schemes_router)
app.include_router(applications_router)
app.include_router(officer_router)
app.include_router(health_router)
app.include_router(assist_router)
app.include_router(calls_router)
app.include_router(voice_router)
app.include_router(voice_ws_router)
app.include_router(demo_router)

# Ensure static folder exists and mount static assets
os.makedirs("app/static", exist_ok=True)
app.mount("/static", StaticFiles(directory="app/static", html=True), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    index_path = os.path.join("app", "static", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return FileResponse(os.path.join("app", "static", "index.html"))


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
