"""Tests for GovAI API contract freezing, error envelope, tracing, OpenAPI drift, and CORS/WS security."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.seed import reset_database
from app.main import app


@pytest.fixture(autouse=True)
async def ensure_db():
    await reset_database()


def test_openapi_spec_up_to_date():
    """Verify docs/openapi.json is strictly up-to-date with app.openapi()."""
    spec_path = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
    assert spec_path.is_file(), "docs/openapi.json does not exist. Run 'python -m scripts.export_openapi' to generate it."

    on_disk = json.loads(spec_path.read_text(encoding="utf-8"))
    in_memory = app.openapi()

    assert on_disk == in_memory, (
        "docs/openapi.json is out-of-date with app.openapi(). "
        "Run 'python -m scripts.export_openapi' to update the OpenAPI specification file."
    )


def test_every_api_route_has_metadata():
    """Every route under /api/v1 must have explicit response_model, summary, and domain tag."""
    allowed_tags = {
        "auth",
        "citizens",
        "documents",
        "schemes",
        "applications",
        "assist",
        "voice",
        "calls",
        "healthcare",
        "officer",
        "demo",
        "health",
    }
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/v1") and route.include_in_schema:
            assert route.response_model is not None, f"Route {route.methods} {route.path} missing response_model"
            assert route.summary is not None and len(route.summary.strip()) > 0, f"Route {route.methods} {route.path} missing summary"
            assert route.tags and len(route.tags) > 0, f"Route {route.methods} {route.path} missing tags"
            for tag in route.tags:
                assert tag in allowed_tags, f"Route {route.methods} {route.path} has unauthorized tag '{tag}'"


def test_every_openapi_path_documented_in_api_contract():
    """Verify that every route path in docs/openapi.json appears in docs/API_CONTRACT.md."""
    contract_path = Path(__file__).resolve().parent.parent / "docs" / "API_CONTRACT.md"
    assert contract_path.is_file(), "docs/API_CONTRACT.md does not exist."
    contract_text = contract_path.read_text(encoding="utf-8")

    spec_path = Path(__file__).resolve().parent.parent / "docs" / "openapi.json"
    schema = json.loads(spec_path.read_text(encoding="utf-8"))

    for path in schema["paths"].keys():
        assert path in contract_text, f"Path '{path}' in openapi.json is missing from docs/API_CONTRACT.md"


@pytest.mark.asyncio
async def test_error_envelope_404_preserves_detail_and_adds_envelope():
    """404 contains legacy detail and unified error envelope with NOT_FOUND."""
    token = generate_citizen_token(1)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/applications/APP-NONEXISTENT-9999", headers={"X-Citizen-Token": token})
        assert res.status_code == 404
        data = res.json()
        assert "detail" in data
        assert "error" in data
        assert data["error"]["code"] == "NOT_FOUND"
        assert "message" in data["error"]
        assert "request_id" in data["error"]
        assert data["error"]["request_id"].startswith("req-")


@pytest.mark.asyncio
async def test_error_envelope_401_unauthorized():
    """401 unauthorized returns code UNAUTHORIZED in error envelope."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/citizens/1/vault")  # Missing X-Citizen-Token
        assert res.status_code == 401
        data = res.json()
        assert "detail" in data
        assert "error" in data
        assert data["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_error_envelope_422_field_validation_details():
    """422 schema validation returns error.details with list of field and message."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post("/api/v1/citizens", json={"phone": "123"})  # missing full_name, invalid phone
        assert res.status_code == 422
        data = res.json()
        assert "detail" in data
        assert "error" in data
        assert data["error"]["code"] == "UNPROCESSABLE"
        details = data["error"]["details"]
        assert isinstance(details, list)
        assert len(details) > 0
        for item in details:
            assert "field" in item
            assert "message" in item


@pytest.mark.asyncio
async def test_error_envelope_409_duplicate_appointment():
    """409 duplicate appointment booking returns custom code DUPLICATE_APPOINTMENT."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        fac_res = await ac.get("/api/v1/healthcare/facilities?specialty=general_medicine", headers=headers)
        slot_id = fac_res.json()[0]["next_available_slots"][0]["id"]

        # First booking succeeds
        b1 = await ac.post(
            "/api/v1/healthcare/appointments",
            headers=headers,
            json={"citizen_id": 1, "slot_id": slot_id, "specialty": "general_medicine"},
        )
        assert b1.status_code in (200, 201)

        # Same citizen booking same specialty on same slot again -> 409 DUPLICATE_APPOINTMENT
        b2 = await ac.post(
            "/api/v1/healthcare/appointments",
            headers=headers,
            json={"citizen_id": 1, "slot_id": slot_id, "specialty": "general_medicine"},
        )
        assert b2.status_code == 409
        data = b2.json()
        assert "detail" in data
        assert "error" in data
        assert data["error"]["code"] == "DUPLICATE_APPOINTMENT"


@pytest.mark.asyncio
async def test_error_envelope_500_masks_internal_exception():
    """Forced 500 returns code INTERNAL without exposing raw stack or internal text."""
    with patch("app.api.v1.schemes.load_rules", side_effect=RuntimeError("Secret database crashed with password123")):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
            res = await ac.get("/api/v1/schemes")
            assert res.status_code == 500
            data = res.json()
            assert "detail" in data
            assert "error" in data
            assert data["error"]["code"] == "INTERNAL"
            assert "password123" not in json.dumps(data)
            assert "Secret database crashed" not in json.dumps(data)


@pytest.mark.asyncio
async def test_x_request_id_middleware_echo_and_generation():
    """Valid X-Request-ID is echoed; missing or invalid is generated; always in response header."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Missing header -> Generated
        r1 = await ac.get("/health")
        assert "X-Request-ID" in r1.headers
        gen_id = r1.headers["X-Request-ID"]
        assert gen_id.startswith("req-")

        # 2. Valid incoming header -> Echoed
        custom_id = "client-trace-12345"
        r2 = await ac.get("/health", headers={"X-Request-ID": custom_id})
        assert r2.headers["X-Request-ID"] == custom_id

        # 3. Invalid header with injection -> Generated clean req- ID
        evil_id = "req; DROP TABLE citizens; --"
        r3 = await ac.get("/health", headers={"X-Request-ID": evil_id})
        assert r3.headers["X-Request-ID"] != evil_id
        assert r3.headers["X-Request-ID"].startswith("req-")


@pytest.mark.asyncio
async def test_cors_preflight_allowed_vs_refused():
    """CORS preflight from ALLOWED_ORIGINS gets 200 with Allow-Origin; evil origin does not."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
        # Allowed origin preflight
        r_good = await ac.options(
            "/api/v1/schemes",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Citizen-Token",
            },
        )
        assert r_good.status_code == 200
        assert r_good.headers.get("access-control-allow-origin") == "http://localhost:3000"

        # Disallowed origin preflight
        r_evil = await ac.options(
            "/api/v1/schemes",
            headers={
                "Origin": "http://malicious-site.com",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "X-Citizen-Token",
            },
        )
        assert r_evil.headers.get("access-control-allow-origin") is None


def test_websocket_origin_enforcement_in_non_demo_mode():
    """In DEMO_MODE=false, WebSocket handshake from unauthorized Origin is rejected before auth."""
    settings = get_settings()
    with patch.object(settings, "DEMO_MODE", False), \
         patch.object(settings, "GEMINI_API_KEY", "prod-gemini-key"), \
         patch.object(settings, "OFFICER_API_KEY", "prod-officer-key-12345"), \
         patch.object(settings, "OFFICER_PASSWORD", "prod-officer-password-12345"), \
         patch.object(settings, "CITIZEN_TOKEN_SECRET", "prod-citizen-token-secret-12345"), \
         patch.object(settings, "WS_ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:5173"):
        with TestClient(app) as client:
            # Disallowed origin should be rejected with 4403 closure
            with pytest.raises(WebSocketDisconnect) as exc_info:
                with client.websocket_connect("/api/v1/voice/ws", headers={"Origin": "http://evil-attacker.com"}):
                    pass
            assert exc_info.value.code == 4403


@pytest.mark.asyncio
async def test_serve_demo_ui_disabled_returns_404():
    """When SERVE_DEMO_UI=false, requesting /demo-ui returns 404."""
    settings = get_settings()
    with patch.object(settings, "SERVE_DEMO_UI", False):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ac:
            res = await ac.get("/demo-ui")
            assert res.status_code == 404
