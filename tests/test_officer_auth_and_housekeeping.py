"""Tests for hardened officer login, IP/global lockout, WebSocket origin enforcement, and git housekeeping."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

from starlette.websockets import WebSocketDisconnect
from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter
from app.main import app


@pytest.fixture(autouse=True)
def reset_rate_limits():
    global_rate_limiter.set_time_func(None)
    global_rate_limiter.reset()
    yield
    global_rate_limiter.set_time_func(None)
    global_rate_limiter.reset()


def test_invalid_officer_names_rejected_with_422():
    """Verify OfficerLoginRequest.name validates pattern, rejects colons/symbols, and collapses whitespace."""
    client = TestClient(app)
    settings = get_settings()

    invalid_names = [
        "A",  # Too short (< 2 chars)
        "",  # Empty
        "   ",  # Only whitespace
        "Officer:Admin",  # Contains colon
        "Officer:Raman",  # Contains colon
        ":officer",  # Contains colon
        "Officer@Gov",  # Invalid symbol @
        "Officer#1",  # Invalid symbol #
        "Admin!",  # Invalid symbol !
        "Officer$Special",  # Invalid symbol $
        "A" * 41,  # Too long (> 40 chars)
    ]

    for name in invalid_names:
        res = client.post(
            "/api/v1/officer/login",
            json={"name": name, "password": settings.OFFICER_PASSWORD},
        )
        assert res.status_code == 422, f"Expected 422 for name='{name}', got {res.status_code}"

    # Valid names (letters, digits, spaces, dots, apostrophes, hyphens, 2-40 chars)
    valid_names = [
        ("Officer K. Raman", "Officer K. Raman"),
        ("  Officer   K.   Raman  ", "Officer K. Raman"),  # Trimmed & collapsed spaces
        ("O'Connor", "O'Connor"),
        ("Officer-1", "Officer-1"),
        ("Dr. Abdul-Kalam", "Dr. Abdul-Kalam"),
    ]

    for raw_name, expected_name in valid_names:
        res = client.post(
            "/api/v1/officer/login",
            json={"name": raw_name, "password": settings.OFFICER_PASSWORD},
        )
        assert res.status_code == 200, f"Expected 200 for valid name='{raw_name}', got {res.status_code}: {res.text}"
        data = res.json()
        assert data["officer"] == expected_name


def test_rotating_names_does_not_reset_per_ip_lockout():
    """Verify failed attempts lock out by client IP, and changing names does not bypass the lockout."""
    client = TestClient(app)

    # Enable proxy trust so we can test with explicit X-Forwarded-For IP
    with patch.object(get_settings(), "TRUST_PROXY", True):
        test_ip = "192.168.1.100"
        headers = {"X-Forwarded-For": test_ip}

        # 4 failed attempts with rotating names return 401
        for i in range(1, 5):
            res = client.post(
                "/api/v1/officer/login",
                json={"name": f"Officer Name {i}", "password": f"wrong-pass-{i}"},
                headers=headers,
            )
            assert res.status_code == 401, f"Attempt {i} returned {res.status_code}"

        # 5th attempt from the same IP with yet another name triggers 429 IP lockout
        res5 = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer Name 5", "password": "wrong-pass-5"},
            headers=headers,
        )
        assert res5.status_code == 429
        assert "Retry-After" in res5.headers
        assert int(res5.headers["Retry-After"]) > 0
        assert "too many failed login attempts from this ip" in res5.json()["detail"].lower()

        # Subsequent attempts are also locked out
        res6 = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer Name 6", "password": "wrong-pass-6"},
            headers=headers,
        )
        assert res6.status_code == 429


def test_global_cooldown_triggers_and_expires_with_injectable_clock():
    """Verify 20 failures globally in 10 minutes trigger 2-minute cooldown for everyone, and expires."""
    client = TestClient(app)
    settings = get_settings()

    current_time = 1000000.0
    global_rate_limiter.set_time_func(lambda: current_time)

    with patch.object(settings, "TRUST_PROXY", True):
        # 19 failed attempts from distinct IPs return 401 (no single IP exceeds 5)
        for i in range(1, 20):
            res = client.post(
                "/api/v1/officer/login",
                json={"name": f"Officer {i}", "password": f"wrong-pass-{i}"},
                headers={"X-Forwarded-For": f"10.20.{i}.1"},
            )
            assert res.status_code == 401, f"Attempt {i} returned {res.status_code}"

        # 20th failed attempt globally triggers 2-minute global cooldown (429)
        res20 = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer 20", "password": "wrong-pass-20"},
            headers={"X-Forwarded-For": "10.20.20.1"},
        )
        assert res20.status_code == 429
        assert "Retry-After" in res20.headers
        assert "cool-down" in res20.json()["detail"].lower()

        # Any attempt from a brand-new IP is now also blocked by global cooldown
        res_fresh = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer Fresh", "password": settings.OFFICER_PASSWORD},
            headers={"X-Forwarded-For": "10.20.99.1"},
        )
        assert res_fresh.status_code == 429
        assert "cool-down" in res_fresh.json()["detail"].lower()

        # Advance injectable clock by 121 seconds (past 2-minute / 120s cooldown)
        current_time += 121.0

        # Login from the fresh IP now succeeds with correct credentials
        res_unblocked = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer Fresh", "password": settings.OFFICER_PASSWORD},
            headers={"X-Forwarded-For": "10.20.99.1"},
        )
        assert res_unblocked.status_code == 200
        assert res_unblocked.json()["officer"] == "Officer Fresh"


def test_correct_login_resets_ip_counter():
    """Verify a successful officer login clears the failed attempt counter for that IP."""
    client = TestClient(app)
    settings = get_settings()

    with patch.object(settings, "TRUST_PROXY", True):
        headers = {"X-Forwarded-For": "192.168.1.150"}

        # 3 failed attempts from this IP
        for i in range(3):
            res = client.post(
                "/api/v1/officer/login",
                json={"name": "Officer ResetTest", "password": f"bad-{i}"},
                headers=headers,
            )
            assert res.status_code == 401

        # Successful login resets the counter for this IP
        res_ok = client.post(
            "/api/v1/officer/login",
            json={"name": "Officer ResetTest", "password": settings.OFFICER_PASSWORD},
            headers=headers,
        )
        assert res_ok.status_code == 200

        # 3 more failed attempts should not trigger lockout because counter was reset
        for i in range(3):
            res = client.post(
                "/api/v1/officer/login",
                json={"name": "Officer ResetTest", "password": f"bad-again-{i}"},
                headers=headers,
            )
            assert res.status_code == 401


def test_websocket_origin_enforcement_non_demo():
    """Verify non-demo mode accepts same-origin (host:port == Host header) and refuses foreign origin with 4403."""
    client = TestClient(app)
    settings = get_settings()

    with patch.object(settings, "DEMO_MODE", False):
        # 1. Foreign origin is refused with close code 4403 before authentication
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(
                "/api/v1/voice/ws",
                headers={"Origin": "http://evil-attacker.com", "Host": "testserver"},
            ) as ws:
                ws.receive_json()
        assert exc_info.value.code == 4403

        # 2. Same-origin (Origin host:port matches Host header) is accepted
        with client.websocket_connect(
            "/api/v1/voice/ws",
            headers={"Origin": "http://testserver", "Host": "testserver"},
        ) as ws:
            # Successfully accepted connection; now perform normal auth handshake check
            ws.send_text("invalid_json_trigger")
            msg = ws.receive_json()
            assert msg.get("code") == "AUTH_FAILED"

        # 3. Explicitly allowed origin from WS_ALLOWED_ORIGINS is accepted
        with client.websocket_connect(
            "/api/v1/voice/ws",
            headers={"Origin": "http://localhost:3000", "Host": "testserver"},
        ) as ws:
            ws.send_text("invalid_json_trigger")
            msg = ws.receive_json()
            assert msg.get("code") == "AUTH_FAILED"


def test_git_does_not_track_env_or_wav_files():
    """Verify that git does not track any .env file or *.wav audio files."""
    try:
        proc = subprocess.run(
            ["git", "ls-files"],
            capture_output=True,
            text=True,
            check=True,
        )
    except Exception as exc:
        pytest.skip(f"git command not available: {exc}")

    tracked_files = proc.stdout.splitlines()

    tracked_env = [f for f in tracked_files if f == ".env" or f.endswith("/.env") or f.endswith("\\.env")]
    tracked_wav = [f for f in tracked_files if f.lower().endswith(".wav")]

    assert not tracked_env, f"Git is tracking .env secrets: {tracked_env}"
    assert not tracked_wav, f"Git is tracking *.wav audio files: {tracked_wav}"
