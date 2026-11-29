"""Tests for Web UI routes, Jinja templates, CSP headers, and officer session authentication."""

from __future__ import annotations

from pathlib import Path
import re
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter
from app.core.security import generate_citizen_token, generate_officer_token
from app.main import app

ALL_HTML_ROUTES = [
    "/",
    "/login",
    "/register",
    "/dashboard",
    "/schemes",
    "/schemes/RATION_BPL",
    "/documents",
    "/apply/RATION_BPL",
    "/applications",
    "/applications/APP-TEST-1234",
    "/notifications",
    "/healthcare",
    "/shop",
    "/officer/login",
    "/officer",
    "/officer/queue",
    "/officer/applications/APP-TEST-1234",
    "/officer/documents",
    "/officer/calls",
]

EXPECTED_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "connect-src 'self' ws: wss:; "
    "media-src 'self' blob: data:; "
    "frame-ancestors 'none';"
)


@pytest.fixture(autouse=True)
def reset_rate_limits():
    global_rate_limiter.reset()
    yield
    global_rate_limiter.reset()


def test_all_19_html_routes_render_200_and_contain_no_api_data():
    """Verify all 19 required HTML routes return 200 with HTML and no embedded backend data."""
    client = TestClient(app)

    for route in ALL_HTML_ROUTES:
        res = client.get(route)
        assert res.status_code == 200, f"Route {route} returned status {res.status_code}"
        assert "text/html" in res.headers.get("content-type", "").lower()
        html = res.text
        assert "<!DOCTYPE html>" in html or "<html" in html
        assert "data-page=" in html

        # Ensure no server-rendered DB models or JSON arrays leaked into raw HTML
        assert '"items":' not in html
        assert '"vault_profile":' not in html
        assert '"extracted_data":' not in html


def test_csp_and_cache_control_headers_on_html_routes():
    """Verify CSP and Cache-Control headers match requirements on HTML routes."""
    client = TestClient(app)

    for route in ["/", "/login", "/dashboard", "/officer", "/officer/queue"]:
        res = client.get(route)
        assert res.status_code == 200
        csp = res.headers.get("Content-Security-Policy")
        assert csp == EXPECTED_CSP, f"Unexpected CSP header on {route}: {csp}"
        assert res.headers.get("Cache-Control") == "no-store"
        assert res.headers.get("X-Frame-Options") == "DENY"


def test_template_safety_no_inline_scripts_or_handlers():
    """Verify that no HTML template contains inline scripts or on* event handlers."""
    templates_root = Path(__file__).resolve().parent.parent / "app" / "web" / "templates"
    assert templates_root.is_dir()

    html_files = list(templates_root.rglob("*.html"))
    assert len(html_files) >= 15, f"Found only {len(html_files)} templates"

    inline_script_regex = re.compile(r"<script(?![^>]*src=)[^>]*>(?!<\/script>)", re.IGNORECASE)
    inline_handler_regex = re.compile(r"\son[a-zA-Z]+\s*=", re.IGNORECASE)

    for file_path in html_files:
        content = file_path.read_text(encoding="utf-8")
        assert not inline_script_regex.search(content), (
            f"Forbidden inline <script> tag detected in template: {file_path}"
        )
        assert not inline_handler_regex.search(content), (
            f"Forbidden inline event handler (on*) detected in template: {file_path}"
        )


def test_officer_login_success():
    """Verify POST /api/v1/officer/login issues an HMAC officer token."""
    client = TestClient(app)
    settings = get_settings()

    res = client.post(
        "/api/v1/officer/login",
        json={"name": "Officer K. Raman", "password": settings.OFFICER_PASSWORD},
    )
    assert res.status_code == 200
    data = res.json()
    assert "token" in data
    assert "expires_at" in data
    assert data["officer"] == "Officer K. Raman"
    assert data["token"].startswith("b2ZmaWNlcjp")


def test_officer_login_invalid_password_and_lockout():
    """Verify invalid password returns 401, and 5 consecutive failures triggers 429 lockout."""
    client = TestClient(app)

    # 4 invalid attempts return 401
    for i in range(4):
        res = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer Locked", "password": f"wrong-pass-{i}"},
        )
        assert res.status_code == 401, f"Attempt {i+1} returned {res.status_code}"

    # 5th failed attempt triggers 429 lockout
    res5 = client.post(
        "/api/v1/officer/login",
        json={"name": "Officer Locked", "password": "wrong-pass-5"},
    )
    assert res5.status_code == 429
    assert "Retry-After" in res5.headers
    assert int(res5.headers["Retry-After"]) > 0


def test_officer_token_accepted_on_officer_endpoints():
    """Verify valid X-Officer-Token permits access to officer routes."""
    client = TestClient(app)
    token, _ = generate_officer_token("TestOfficer")

    res = client.get("/api/v1/officer/applications", headers={"X-Officer-Token": token})
    assert res.status_code == 200

    # Also verify static X-Officer-Key remains accepted
    settings = get_settings()
    res_key = client.get(
        "/api/v1/officer/applications",
        headers={"X-Officer-Key": settings.OFFICER_API_KEY},
    )
    assert res_key.status_code == 200


def test_officer_token_rejected_when_tampered():
    """Verify tampered or invalid X-Officer-Token is rejected."""
    client = TestClient(app)
    token, _ = generate_officer_token("TestOfficer")
    tampered = token[:-4] + "xxxx"

    res = client.get("/api/v1/officer/applications", headers={"X-Officer-Token": tampered})
    assert res.status_code == 401


def test_mutual_exclusion_citizen_and_officer_tokens():
    """Verify citizen tokens are rejected on officer routes and officer tokens on citizen routes."""
    client = TestClient(app)

    citizen_token = generate_citizen_token(citizen_id=1)
    officer_token, _ = generate_officer_token("Officer Raman")

    # Citizen token used on officer route must be rejected
    res_officer_with_citizen_token = client.get(
        "/api/v1/officer/applications",
        headers={"X-Officer-Token": citizen_token},
    )
    assert res_officer_with_citizen_token.status_code == 401

    res_officer_header_citizen = client.get(
        "/api/v1/officer/applications",
        headers={"X-Citizen-Token": citizen_token},
    )
    assert res_officer_header_citizen.status_code in (401, 403)

    # Officer token used on citizen route must be rejected
    res_citizen_with_officer_token = client.get(
        "/api/v1/citizens/1/vault",
        headers={"X-Citizen-Token": officer_token},
    )
    assert res_citizen_with_officer_token.status_code == 401


def test_serve_web_ui_disabled():
    """Verify all web routes return 404 when SERVE_WEB_UI is False."""
    client = TestClient(app)
    settings = get_settings()

    with patch.object(settings, "SERVE_WEB_UI", False):
        res = client.get("/")
        assert res.status_code == 404
        res_officer = client.get("/officer")
        assert res_officer.status_code == 404


def test_legacy_demo_ui_at_demo_ui_endpoint():
    """Verify /demo-ui serves the legacy single-page demo UI when DEMO_MODE=true."""
    client = TestClient(app)
    settings = get_settings()

    res = client.get("/demo-ui")
    assert res.status_code == 200
    assert "text/html" in res.headers.get("content-type", "").lower()

    with patch.object(settings, "DEMO_MODE", False):
        res_disabled = client.get("/demo-ui")
        assert res_disabled.status_code == 404
