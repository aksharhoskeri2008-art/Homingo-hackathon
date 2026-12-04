from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.core.config import get_settings

templates_dir = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

router = APIRouter(include_in_schema=False)


def render_page(
    request: Request,
    template_name: str,
    page: str,
    extra: dict[str, Any] | None = None,
) -> HTMLResponse:
    settings = get_settings()
    if not settings.SERVE_WEB_UI:
        raise HTTPException(status_code=404, detail="Web UI is disabled")
    context: dict[str, Any] = {
        "lang": "en",
        "demo_mode": settings.DEMO_MODE,
        "page": page,
        "project_name": getattr(settings, "PROJECT_NAME", "JANASEVA AI"),
    }
    if extra:
        context.update(extra)
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context=context,
    )


# ---------------------------------------------------------------------------
# Citizen Portal HTML Routes
# ---------------------------------------------------------------------------


@router.get("/", response_class=HTMLResponse)
async def web_home(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/home.html", page="home")


@router.get("/login", response_class=HTMLResponse)
async def web_login(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/login.html", page="login")


@router.get("/register", response_class=HTMLResponse)
async def web_register(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/register.html", page="register")


@router.get("/dashboard", response_class=HTMLResponse)
async def web_dashboard(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/dashboard.html", page="dashboard")


@router.get("/schemes", response_class=HTMLResponse)
@router.get("/welfare-schemes", response_class=HTMLResponse)
async def web_schemes(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/schemes.html", page="schemes")


@router.get("/schemes/{code}", response_class=HTMLResponse)
async def web_scheme_detail(request: Request, code: str) -> HTMLResponse:
    return render_page(
        request,
        "citizen/scheme_detail.html",
        page="scheme_detail",
        extra={"scheme_code": code},
    )


@router.get("/documents", response_class=HTMLResponse)
async def web_documents(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/documents.html", page="documents")


@router.get("/apply/{code}", response_class=HTMLResponse)
async def web_apply(request: Request, code: str) -> HTMLResponse:
    return render_page(
        request,
        "citizen/apply.html",
        page="apply",
        extra={"scheme_code": code},
    )


@router.get("/applications", response_class=HTMLResponse)
async def web_applications(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/applications.html", page="applications")


@router.get("/applications/{ref_no}", response_class=HTMLResponse)
async def web_application_detail(request: Request, ref_no: str) -> HTMLResponse:
    return render_page(
        request,
        "citizen/application_detail.html",
        page="application_detail",
        extra={"ref_no": ref_no},
    )


@router.get("/notifications", response_class=HTMLResponse)
async def web_notifications(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/notifications.html", page="notifications")


@router.get("/healthcare", response_class=HTMLResponse)
async def web_healthcare(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/healthcare.html", page="healthcare")


@router.get("/shop", response_class=HTMLResponse)
@router.get("/shop-registration", response_class=HTMLResponse)
async def web_shop(request: Request) -> HTMLResponse:
    return render_page(request, "citizen/shop.html", page="shop")


# ---------------------------------------------------------------------------
# Officer Portal HTML Routes
# ---------------------------------------------------------------------------


@router.get("/officer/login", response_class=HTMLResponse)
async def web_officer_login(request: Request) -> HTMLResponse:
    return render_page(request, "officer/login.html", page="officer_login")


@router.get("/officer/queue", response_class=HTMLResponse)
async def web_officer_queue(request: Request) -> HTMLResponse:
    return render_page(request, "officer/queue.html", page="officer_queue")


@router.get("/officer/applications/{ref_no}", response_class=HTMLResponse)
async def web_officer_application_detail(request: Request, ref_no: str) -> HTMLResponse:
    return render_page(
        request,
        "officer/review_detail.html",
        page="officer_review_detail",
        extra={"ref_no": ref_no},
    )


@router.get("/officer/documents", response_class=HTMLResponse)
async def web_officer_documents(request: Request) -> HTMLResponse:
    return render_page(request, "officer/documents.html", page="officer_documents")


@router.get("/officer/calls", response_class=HTMLResponse)
async def web_officer_calls(request: Request) -> HTMLResponse:
    return render_page(request, "officer/calls.html", page="officer_calls")


@router.get("/officer", response_class=HTMLResponse)
async def web_officer_dashboard(request: Request) -> HTMLResponse:
    return render_page(request, "officer/dashboard.html", page="officer_dashboard")
