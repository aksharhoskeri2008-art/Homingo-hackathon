"""Tests for Render deployment readiness, site access code gate, cost guards, and predeploy verification."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import Settings
from app.core.cost_guard import CostGuard, cost_guard
from app.core.site_access import (
    COOKIE_NAME,
    SiteAccessLimiter,
    create_site_access_token,
    is_exempt_from_site_access,
    site_access_limiter,
    verify_site_access_token,
)
from app.api.v1.voice_ws import is_same_origin
from app.main import app
from scripts.predeploy_check import (
    check_openapi_up_to_date,
    check_production_settings,
    check_requirements_pinned,
    check_tracked_forbidden_files,
)


@pytest.fixture(autouse=True)
def reset_guard_states():
    """Reset limiter and cost guard counters between tests."""
    site_access_limiter.reset()
    cost_guard.reset()
    yield
    site_access_limiter.reset()
    cost_guard.reset()


# ==============================================================================
# 1. SEED ON START & PORT / PROXY
# ==============================================================================


def test_seed_on_start_defaults():
    s_demo = Settings.model_construct(DEMO_MODE=True, SEED_ON_START=None)
    assert s_demo.seed_on_start_enabled is True

    s_prod = Settings.model_construct(DEMO_MODE=False, SEED_ON_START=None)
    assert s_prod.seed_on_start_enabled is False

    s_override = Settings.model_construct(DEMO_MODE=False, SEED_ON_START=True)
    assert s_override.seed_on_start_enabled is True


def test_is_same_origin_proxy_handling():
    # Direct matching
    assert is_same_origin("http://example.com", "example.com") is True
    assert is_same_origin("http://evil.com", "example.com") is False

    # Trust proxy disabled: ignores X-Forwarded-Host
    assert is_same_origin(
        origin="https://janaseva.onrender.com",
        host_header="localhost:10000",
        x_forwarded_host="janaseva.onrender.com",
        x_forwarded_proto="https",
        trust_proxy=False,
    ) is False

    # Trust proxy enabled: honours X-Forwarded-Host and X-Forwarded-Proto
    assert is_same_origin(
        origin="https://janaseva.onrender.com",
        host_header="localhost:10000",
        x_forwarded_host="janaseva.onrender.com, proxy.local",
        x_forwarded_proto="https, http",
        trust_proxy=True,
    ) is True

    # Scheme mismatch with forwarded proto
    assert is_same_origin(
        origin="http://janaseva.onrender.com",
        host_header="localhost:10000",
        x_forwarded_host="janaseva.onrender.com",
        x_forwarded_proto="https",
        trust_proxy=True,
    ) is False


@pytest.mark.asyncio
async def test_health_live_endpoint_bypasses_all_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/v1/health/live")
        assert r.status_code == 200
        assert r.json() == {"status": "live"}


# ==============================================================================
# 2. SITE ACCESS CODE GATE
# ==============================================================================


def test_is_exempt_from_site_access():
    assert is_exempt_from_site_access("/access") is True
    assert is_exempt_from_site_access("/access/") is True
    assert is_exempt_from_site_access("/api/v1/health/live") is True
    assert is_exempt_from_site_access("/assets/css/base.css") is True
    assert is_exempt_from_site_access("/robots.txt") is True
    assert is_exempt_from_site_access("/favicon.ico") is True

    assert is_exempt_from_site_access("/") is False
    assert is_exempt_from_site_access("/dashboard") is False
    assert is_exempt_from_site_access("/api/v1/schemes") is False
    assert is_exempt_from_site_access("/health") is False


def test_site_access_token_creation_and_expiry():
    dummy_settings = Settings(CITIZEN_TOKEN_SECRET="test-secret-at-least-32-chars-long-abc")
    token = create_site_access_token(dummy_settings, max_age=10)
    assert verify_site_access_token(token, dummy_settings) is True
    assert verify_site_access_token("garbage:token", dummy_settings) is False

    # Simulated expiration
    current_time = [1000.0]
    site_access_limiter.set_time_func(lambda: current_time[0])
    token2 = create_site_access_token(dummy_settings, max_age=10)
    assert verify_site_access_token(token2, dummy_settings) is True

    # Advance time past expiration
    current_time[0] += 15.0
    assert verify_site_access_token(token2, dummy_settings) is False
    site_access_limiter.set_time_func(None)


def test_site_access_limiter_lockout():
    limiter = SiteAccessLimiter()
    ip = "192.168.1.50"
    for _ in range(4):
        assert limiter.record_failure(ip) is None

    # 5th failure triggers 10m (600s) lockout
    lock_sec = limiter.record_failure(ip)
    assert lock_sec == 600
    assert limiter.check_lockout(ip) is not None

    # Success resets lockout
    limiter.record_success(ip)
    assert limiter.check_lockout(ip) is None


@pytest.mark.asyncio
async def test_site_access_disabled_by_default():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # /access is 404 when disabled
        r_acc = await client.get("/access")
        assert r_acc.status_code == 404

        # Regular route is accessible without cookie
        r_home = await client.get("/")
        assert r_home.status_code == 200


@pytest.mark.asyncio
async def test_site_access_enabled_flow_and_redirects():
    test_code = "demo-passphrase-2026"
    test_settings = Settings(
        SITE_ACCESS_CODE=test_code,
        CITIZEN_TOKEN_SECRET="test-secret-at-least-32-chars-long-abc",
    )

    with patch("app.main.get_settings", return_value=test_settings), \
         patch("app.core.site_access.get_settings", return_value=test_settings):

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=False) as client:
            # 1. Exempt routes pass through
            r_live = await client.get("/api/v1/health/live")
            assert r_live.status_code == 200

            # 2. HTML GET redirects to /access?next=/dashboard
            r_dash = await client.get("/dashboard")
            assert r_dash.status_code == 302
            assert r_dash.headers["location"].startswith("/access?next=")

            # 3. API GET returns 401 {"detail": "site access required"}
            r_api = await client.get("/api/v1/schemes")
            assert r_api.status_code == 401
            assert r_api.json()["detail"] == "site access required"

            # 4. GET /access returns 200 challenge form
            r_page = await client.get("/access?next=/dashboard")
            assert r_page.status_code == 200
            assert "Site Access Required" in r_page.text

            # 5. POST /access with wrong code returns 401
            r_wrong = await client.post("/access", data={"access_code": "wrong-code", "next": "/dashboard"})
            assert r_wrong.status_code == 401
            assert "Invalid access code" in r_wrong.text

            # 6. POST /access with correct code sets cookie and redirects 303
            r_correct = await client.post("/access", data={"access_code": test_code, "next": "/dashboard"})
            assert r_correct.status_code == 303
            assert r_correct.headers["location"] == "/dashboard"
            assert COOKIE_NAME in r_correct.cookies

            # 7. Subsequent request with cookie succeeds
            cookie_val = r_correct.cookies[COOKIE_NAME]
            client.cookies.set(COOKIE_NAME, cookie_val)

            r_dash_ok = await client.get("/dashboard")
            assert r_dash_ok.status_code == 200

            r_api_ok = await client.get("/api/v1/schemes")
            assert r_api_ok.status_code == 200


@pytest.mark.asyncio
async def test_site_access_lockout_on_consecutive_wrong_attempts():
    test_settings = Settings(SITE_ACCESS_CODE="secret-gate")
    with patch("app.core.site_access.get_settings", return_value=test_settings):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            client_headers = {"X-Forwarded-For": "10.10.10.10"}
            for _ in range(4):
                r = await client.post(
                    "/access",
                    data={"access_code": "bad"},
                    headers=client_headers,
                )
                assert r.status_code == 401

            # 5th attempt locks out with 429
            r5 = await client.post(
                "/access",
                data={"access_code": "bad"},
                headers=client_headers,
            )
            assert r5.status_code == 429
            assert "Retry-After" in r5.headers


def test_websocket_site_access_enforcement():
    from starlette.testclient import TestClient

    test_settings = Settings.model_construct(
        SITE_ACCESS_CODE="secret-ws-code",
        CITIZEN_TOKEN_SECRET="test-secret-at-least-32-chars-long-abc",
        DEMO_MODE=True,
    )
    with patch("app.api.v1.voice_ws.get_settings", return_value=test_settings), \
         patch("app.core.site_access.get_settings", return_value=test_settings):
        client = TestClient(app)

        # 1. Connection without cookie rejected with 4401 before accept
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/api/v1/voice/ws"):
                pass
        assert exc_info.value.code == 4401

        # 2. Connection with valid cookie accepted
        token = create_site_access_token(test_settings)
        client.cookies.set(COOKIE_NAME, token)
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": "dummy"})
            msg = ws.receive_json()
            assert msg.get("type") in ("ready", "error")


# ==============================================================================
# 3. COST GUARD & LIMITS
# ==============================================================================


def test_cost_guard_daily_limits_and_rollover():
    test_guard = CostGuard()
    sim_time = [1700000000.0]  # day 1
    test_guard.set_time_func(lambda: sim_time[0])

    test_settings = Settings(LLM_DAILY_CALL_LIMIT=3, VOICE_DAILY_TURN_LIMIT=2)
    with patch("app.core.cost_guard.get_settings", return_value=test_settings):
        assert test_guard.can_call_llm() is True
        test_guard.record_llm_call()
        test_guard.record_llm_call()
        test_guard.record_llm_call()
        assert test_guard.can_call_llm() is False

        assert test_guard.can_call_voice() is True
        test_guard.record_voice_turn()
        test_guard.record_voice_turn()
        assert test_guard.can_call_voice() is False

        stats = test_guard.get_stats()
        assert stats["llm_limit_reached"] is True
        assert stats["voice_limit_reached"] is True

        # Advance to next UTC day (+25 hours)
        sim_time[0] += 25 * 3600
        assert test_guard.can_call_llm() is True
        assert test_guard.can_call_voice() is True

        stats_next = test_guard.get_stats()
        assert stats_next["llm_calls_today"] == 0
        assert stats_next["voice_turns_today"] == 0
        assert stats_next["llm_limit_reached"] is False


@pytest.mark.asyncio
async def test_health_deps_reports_cost_guard_stats():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r = await client.get("/api/v1/health/deps", headers={"X-Officer-Key": "dev-officer-key"})
        assert r.status_code == 200
        data = r.json()
        assert "cost_guard" in data
        assert "llm_calls_today" in data["cost_guard"]
        assert "voice_turns_today" in data["cost_guard"]


# ==============================================================================
# 4. PRE-DEPLOY CHECK FUNCTIONS
# ==============================================================================


def test_predeploy_tracked_forbidden_files():
    assert check_tracked_forbidden_files() is True


def test_predeploy_requirements_pinned():
    assert check_requirements_pinned() is True


def test_predeploy_openapi_up_to_date():
    assert check_openapi_up_to_date() is True


def test_predeploy_production_settings_validation():
    # Pass in demo mode
    assert check_production_settings() is True

    # In non-demo mode with default credentials, should fail
    bad_prod = Settings.model_construct(DEMO_MODE=False, OFFICER_PASSWORD="dev-officer-password")
    with patch("app.core.config.get_settings", return_value=bad_prod):
        assert check_production_settings() is False

    # In non-demo mode with secure credentials, should pass
    good_prod = Settings.model_construct(
        DEMO_MODE=False,
        OFFICER_PASSWORD="Secure-Officer-Password-999!",
        CITIZEN_TOKEN_SECRET="a-very-long-production-citizen-token-secret-at-least-32-chars",
        GEMINI_API_KEY="test-key",
    )
    with patch("app.core.config.get_settings", return_value=good_prod):
        assert check_production_settings() is True
