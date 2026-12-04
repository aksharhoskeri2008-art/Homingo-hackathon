"""Tests for JanaSeva Voice Brain (/api/v1/voice/converse, /api/v1/voice/audio) and UI."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter
from app.main import app
from app.services.gemini_resilience import get_circuit_breaker


@pytest.fixture(autouse=True)
def reset_rate_limits_and_cb():
    global_rate_limiter.reset()
    get_circuit_breaker().reset()
    yield
    global_rate_limiter.reset()
    get_circuit_breaker().reset()


def test_voice_converse_shop_registration_navigation_and_form_fill():
    """Voice converse from '/' for retail shop returns navigate -> /shop with extracted fields."""
    client = TestClient(app)
    with patch.object(get_settings(), "GEMINI_API_KEY", ""), \
         patch("app.services.voice_converse_service.os.getenv", return_value=""):
        res = client.post(
            "/api/v1/voice/converse",
            json={
                "transcript": "Register my retail shop with 4 employees",
                "language": "en-IN",
                "current_page": "/",
                "session_id": "test-voice-sess-1",
            },
        )
        assert res.status_code == 200
        data = res.json()
        assert data["intent"] == "shop_registration"
        assert data["language"] == "en-IN"
        assert data["action"]["type"] == "navigate"
        assert data["action"]["route"] == "/shop"
        assert data["action"]["fields"]["scheme_code"] == "MSME_RETAIL_SHOP"
        assert data["action"]["fields"]["employee_count"] == 4
        assert "aadhaar" in data["reply_text"].lower()
        assert len(data["spoken_text"]) > 0
        assert len(data["suggested_prompts"]) >= 1

        # When already on /shop, returns fill_form or check_eligibility directly
        res2 = client.post(
            "/api/v1/voice/converse",
            json={
                "transcript": "Register a food stall named 'Nandi Tiffins' with 3 employees and check eligibility",
                "language": "en-IN",
                "current_page": "/shop-registration",
                "session_id": "test-voice-sess-1",
            },
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["intent"] == "shop_registration"
        assert data2["action"]["type"] == "check_eligibility"
        assert data2["action"]["fields"]["scheme_code"] == "FOOD_STALL_PERMIT"
        assert data2["action"]["fields"]["employee_count"] == 3
        assert data2["action"]["fields"]["shop_name"] == "Nandi Tiffins"


def test_voice_converse_welfare_and_healthcare_multilingual_grounded():
    """Voice converse grounds welfare and healthcare answers in SQLite DB and supports kn-IN and hi-IN."""
    client = TestClient(app)
    with patch.object(get_settings(), "GEMINI_API_KEY", ""), \
         patch("app.services.voice_converse_service.os.getenv", return_value=""):
        # Kannada welfare query
        res_kn = client.post(
            "/api/v1/voice/converse",
            json={
                "transcript": "ಕರ್ನಾಟಕ ಕಲ್ಯಾಣ ಯೋಜನೆಗಳನ್ನು ಪರಿಶೀಲಿಸಿ",
                "language": "kn-IN",
                "current_page": "/",
            },
        )
        assert res_kn.status_code == 200
        d_kn = res_kn.json()
        assert d_kn["language"] == "kn-IN"
        assert d_kn["intent"] == "welfare"
        assert d_kn["action"]["type"] == "navigate"
        assert d_kn["action"]["route"] == "/schemes"
        assert len(d_kn["spoken_text"]) > 0

        # Hindi healthcare query with pincode and specialty
        res_hi = client.post(
            "/api/v1/voice/converse",
            json={
                "transcript": "560001 में dental स्वास्थ्य केंद्र खोजें",
                "language": "hi-IN",
                "current_page": "/healthcare",
            },
        )
        assert res_hi.status_code == 200
        d_hi = res_hi.json()
        assert d_hi["language"] == "hi-IN"
        assert d_hi["intent"] == "healthcare"
        assert d_hi["action"]["type"] == "fill_form"
        assert d_hi["action"]["route"] == "/healthcare"
        assert d_hi["action"]["fields"]["pincode"] == "560001"
        assert d_hi["action"]["fields"]["specialty"] == "dental"
        # Grounded in seeded SQLite facility names
        assert "Bowring" in d_hi["reply_text"] or "Shivajinagar" in d_hi["reply_text"]


def test_voice_audio_endpoint_fallback_and_gemini_path():
    """POST /api/v1/voice/audio accepts .wav/.webm without Whisper and gracefully falls back if offline."""
    client = TestClient(app)
    minimal_wav = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x80>\x00\x00\x00}\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"

    # 1. Fallback when GEMINI_API_KEY is unset/placeholder (no 500 error)
    with patch.object(get_settings(), "GEMINI_API_KEY", ""), \
         patch("app.services.voice_converse_service.os.getenv", return_value=""):
        res_fb = client.post(
            "/api/v1/voice/audio",
            files={"file": ("clip.wav", minimal_wav, "audio/wav")},
            data={"language": "en-IN", "current_page": "/"},
        )
    assert res_fb.status_code == 200
    fb_data = res_fb.json()
    assert fb_data["language"] == "en-IN"
    assert fb_data["action"]["type"] == "none"
    assert len(fb_data["reply_text"]) > 0
    assert len(fb_data["suggested_prompts"]) == 3

    # 2. Gemini multimodal path when API key is set (mocked google.genai client)
    fake_json = (
        '{"transcript":"Register my retail shop with 4 employees",'
        '"reply_text":"Opening Shop Registration for MSME Retail Enterprise Trade Licence with 4 employees.",'
        '"spoken_text":"Opening Shop Registration with 4 employees.",'
        '"language":"en-IN",'
        '"intent":"shop_registration",'
        '"action":{"type":"navigate","route":"/shop","fields":{"scheme_code":"MSME_RETAIL_SHOP","employee_count":4,"commercial_zone":true}},'
        '"suggested_prompts":["Check eligibility","List required documents","Open Healthcare"]}'
    )
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(return_value=SimpleNamespace(text=fake_json))
            )
        )
    )
    with patch("app.services.voice_converse_service.os.getenv", side_effect=lambda k, d=None: "test-gemini-key" if k == "GEMINI_API_KEY" else ("gemini-3.5-flash-lite" if k == "GEMINI_MODEL" else d)), \
         patch("google.genai.Client", return_value=fake_client):
        res_gem = client.post(
            "/api/v1/voice/audio",
            files={"file": ("clip.wav", minimal_wav, "audio/wav")},
            data={"language": "en-IN", "current_page": "/"},
        )
    assert res_gem.status_code == 200
    g_data = res_gem.json()
    assert g_data["transcript"] == "Register my retail shop with 4 employees"
    assert g_data["intent"] == "shop_registration"
    assert g_data["action"]["type"] == "navigate"
    assert g_data["action"]["route"] == "/shop"
    assert g_data["action"]["fields"]["employee_count"] == 4


def test_persistent_voice_assistant_ui_and_shop_registration_alias():
    """Verify persistent JanaSeva Voice Assistant UI is present across all main portal pages and /shop-registration works."""
    client = TestClient(app)
    for route in ("/", "/schemes", "/healthcare", "/shop", "/shop-registration"):
        res = client.get(route)
        assert res.status_code == 200
        html = res.text
        assert "JanaSeva Voice Assistant" in html
        assert 'id="voiceLangBar"' in html
        assert 'data-voice-lang="en-IN"' in html
        assert 'data-voice-lang="kn-IN"' in html
        assert 'data-voice-lang="hi-IN"' in html
        assert 'id="ttsMuteToggleBtn"' in html
        assert 'data-demo-prompt="Register my retail shop with 4 employees"' in html

    js_res = client.get("/assets/js/assistant.js")
    assert js_res.status_code == 200
    js = js_res.text
    assert "/api/v1/voice/converse" in js
    assert "/api/v1/voice/audio" in js
    assert "SpeechRecognition" in js
    assert "MediaRecorder" in js
    assert "speechSynthesis" in js
