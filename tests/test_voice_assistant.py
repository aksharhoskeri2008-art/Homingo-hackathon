"""Tests for JanaSeva Voice Assistant endpoints, shared portal widget markup, and Render-safe requirements."""

from __future__ import annotations

from pathlib import Path
import re
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter
from app.main import app
from app.services.gemini_resilience import get_circuit_breaker

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def reset_state():
    global_rate_limiter.reset()
    get_circuit_breaker().reset()
    yield
    global_rate_limiter.reset()
    get_circuit_breaker().reset()


@pytest.mark.parametrize(
    "transcript,expected_intent,expected_route",
    [
        ("Check Karnataka welfare schemes", "welfare", "/schemes"),
        ("Find nearby healthcare support", "healthcare", "/healthcare"),
        ("Register my retail shop with 4 employees", "shop_registration", "/shop"),
    ],
)
def test_voice_converse_all_three_domains_without_api_key(
    transcript: str,
    expected_intent: str,
    expected_route: str,
):
    """POST /api/v1/voice/converse returns 200 and valid structured payload for all three domains in offline fallback."""
    client = TestClient(app)
    with patch.object(get_settings(), "GEMINI_API_KEY", ""), \
         patch("app.services.voice_converse_service.os.getenv", return_value=""):
        res = client.post(
            "/api/v1/voice/converse",
            json={
                "transcript": transcript,
                "language": "en-IN",
                "current_page": "/",
                "session_id": "test-voice-assistant-sess",
            },
        )

    assert res.status_code == 200
    data = res.json()
    assert isinstance(data.get("reply_text"), str) and len(data["reply_text"].strip()) > 0
    assert isinstance(data.get("spoken_text"), str) and len(data["spoken_text"].strip()) > 0
    assert data.get("intent") == expected_intent
    assert isinstance(data.get("action"), dict)
    assert data["action"].get("type") in {"navigate", "fill_form", "check_eligibility", "none"}
    assert data["action"].get("route") == expected_route
    assert isinstance(data["action"].get("fields"), dict)


@pytest.mark.parametrize(
    "route",
    ["/", "/schemes", "/healthcare", "/shop", "/shop-registration"],
)
def test_portal_pages_include_voice_assistant_markup_and_script(route: str):
    """Rendered HTML of Home, Welfare Schemes, Healthcare, and Shop Registration includes JanaSeva Voice Assistant."""
    client = TestClient(app)
    res = client.get(route)
    assert res.status_code == 200
    html = res.text

    assert "JanaSeva Voice Assistant" in html
    assert 'id="janasevaAssistantContainer"' in html
    assert 'id="assistantLauncher"' in html
    assert 'id="assistantDrawer"' in html
    assert 'src="/assets/js/assistant.js"' in html


def test_requirements_txt_has_no_heavy_ml_or_windows_only_packages():
    """requirements.txt must not include heavy local ML weights or Windows-only packages for Render Free Tier."""
    req_path = REPO_ROOT / "requirements.txt"
    assert req_path.is_file()

    content = req_path.read_text(encoding="utf-8")
    packages: set[str] = set()
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        pkg = re.split(r"[=><~;\[]", line)[0].strip().lower().replace("_", "-")
        if pkg:
            packages.add(pkg)

    forbidden = {
        "torch",
        "torchvision",
        "torchaudio",
        "whisper",
        "openai-whisper",
        "faster-whisper",
        "transformers",
        "sentence-transformers",
        "tensorflow",
        "pyttsx3",
        "sounddevice",
        "pywin32",
        "pypiwin32",
        "pywinpty",
        "win32core",
    }
    found = packages & forbidden
    assert not found, f"Forbidden heavy ML or Windows-only packages found in requirements.txt: {sorted(found)}"
