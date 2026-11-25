import base64
import io
import wave
from fastapi import HTTPException
import httpx
import pytest

from app.core.config import Settings
from app.core.security import generate_citizen_token
from app.db.seed import reset_database
from app.main import app
from app.services.i18n import CATALOG, t
from app.voice.languages import LANGUAGES, get_language_info
from app.voice.providers import (
    MockSTT,
    MockTTS,
    STTProvider,
    TTSProvider,
    VoiceError,
    generate_mock_wav_base64,
    generate_mock_wav_bytes,
)
from app.voice.voice_service import (
    VoiceService,
    concatenate_wav_base64_chunks,
    split_into_sentences,
)
import app.api.v1.voice as voice_api_module

settings = Settings()
OFFICER_HEADERS = {"X-Officer-Key": settings.OFFICER_API_KEY}


def test_every_catalog_key_exists_for_en_hi_kn() -> None:
    """7. Every catalog key must exist for en, hi, and kn (fails if one is missing)."""
    assert len(CATALOG) > 0
    for key, lang_map in CATALOG.items():
        assert "en" in lang_map, f"Key '{key}' missing English translation"
        assert "hi" in lang_map, f"Key '{key}' missing Hindi translation"
        assert "kn" in lang_map, f"Key '{key}' missing Kannada translation"
        # Ensure strings are non-empty
        assert len(lang_map["en"].strip()) > 0
        assert len(lang_map["hi"].strip()) > 0
        assert len(lang_map["kn"].strip()) > 0

    # Test parameter formatting and missing param error
    greeting = t("assist.greeting", "kn")
    assert "GovAI" in greeting

    stt_err_hi = t("voice.stt_failed", "hi")
    assert "क्षमा करें" in stt_err_hi

    # Missing parameter must raise KeyError
    with pytest.raises(KeyError) as exc_info:
        t("assist.schemes_list", "en")
    assert "schemes" in str(exc_info.value)


def test_sentence_splitting_en_hi_kn_and_1200_chars() -> None:
    """4. Sentence splitting for English, Hindi (danda), and Kannada text, including 1200 chars."""
    # English sentences
    en_text = "First sentence. Second sentence? Third sentence! Fourth sentence."
    en_chunks = split_into_sentences(en_text, max_chars=40)
    assert len(en_chunks) >= 2
    for c in en_chunks:
        assert len(c) <= 40

    # Hindi with Devanagari danda (।)
    hi_text = "पहला वाक्य। दूसरा वाक्य? तीसरा वाक्य! चौथा वाक्य।"
    hi_chunks = split_into_sentences(hi_text, max_chars=35)
    assert len(hi_chunks) >= 2
    for c in hi_chunks:
        assert len(c) <= 35

    # Kannada text
    kn_text = "ಇದು ಮೊದಲ ವಾಕ್ಯ. ಇದು ಎರಡನೇ ವಾಕ್ಯ? ಇದು ಮೂರನೇ ವಾಕ್ಯ!"
    kn_chunks = split_into_sentences(kn_text, max_chars=35)
    assert len(kn_chunks) >= 2
    for c in kn_chunks:
        assert len(c) <= 35

    # 1200-character long text with multiple sentences
    single_unit = "This is a comprehensive test sentence explaining the eligibility requirements for government welfare programs. "
    long_text = single_unit * 11  # ~1232 chars
    assert len(long_text) >= 1200

    chunks = split_into_sentences(long_text, max_chars=450)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk) <= 450
    # Combined content should cover the input
    combined = " ".join(chunks)
    assert "eligibility requirements" in combined


def test_wav_concatenation_produces_valid_wav_with_combined_frames() -> None:
    """4. WAV concatenation produces a valid WAV with the combined frame count."""
    # Generate two 0.5s mock WAVs (4000 frames each at 16kHz)
    w1 = generate_mock_wav_base64()
    w2 = generate_mock_wav_base64()

    combined_b64, is_wav = concatenate_wav_base64_chunks([w1, w2])
    assert is_wav is True

    # Verify frame count of combined WAV
    raw_bytes = base64.b64decode(combined_b64)
    with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 16000
        assert wf.getnframes() == 8000  # 4000 + 4000


def test_language_mapping_and_fallback_for_unknown_codes() -> None:
    """3. Languages mapping and fallback for unknown codes."""
    # Known languages
    kn_info = get_language_info("kn")
    assert kn_info.code == "kn"
    assert kn_info.sarvam_code == "kn-IN"
    assert kn_info.default_speaker == "chaitra_kn_conversation"

    hi_info = get_language_info("hi-IN")
    assert hi_info.code == "hi"
    assert hi_info.sarvam_code == "hi-IN"

    # Unsupported or unknown falls back to "en"
    fallback_info = get_language_info("xyz-unknown")
    assert fallback_info.code == "en"
    assert fallback_info.sarvam_code == "en-IN"
    assert fallback_info.default_speaker == "aditi_en_stories"

    assert "ta" in LANGUAGES
    assert "te" in LANGUAGES


@pytest.mark.asyncio
async def test_audio_upload_validation_oversize_wrong_type_and_magic_bytes() -> None:
    """6. Reject oversize (413), wrong type (415), and accept valid WAV magic bytes."""
    token = generate_citizen_token(1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Oversize (> 10 MB) -> 413
        oversize_data = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"X" * (10 * 1024 * 1024 + 100)
        res_413 = await client.post(
            "/api/v1/voice/turn",
            data={"citizen_id": 1},
            files={"file": ("big.wav", oversize_data, "audio/wav")},
            headers={"X-Citizen-Token": token},
        )
        assert res_413.status_code == 413

        # 2. Unsupported Content-Type -> 415
        res_415_mime = await client.post(
            "/api/v1/voice/turn",
            data={"citizen_id": 1},
            files={"file": ("image.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20, "image/png")},
            headers={"X-Citizen-Token": token},
        )
        assert res_415_mime.status_code == 415

        # 3. Declared as audio/wav but garbage magic bytes -> 415
        res_415_magic = await client.post(
            "/api/v1/voice/turn",
            data={"citizen_id": 1},
            files={"file": ("fake.wav", b"NOT_A_WAV_HEADER_HERE_12345", "audio/wav")},
            headers={"X-Citizen-Token": token},
        )
        assert res_415_magic.status_code == 415

        # 4. Valid WAV magic bytes -> 200
        valid_wav = generate_mock_wav_bytes()
        res_200 = await client.post(
            "/api/v1/voice/turn",
            data={"citizen_id": 1},
            files={"file": ("valid.wav", valid_wav, "audio/wav")},
            headers={"X-Citizen-Token": token},
        )
        assert res_200.status_code == 200
        assert res_200.json()["transcript"] != ""


def test_voice_rate_limiting_21st_turn_returns_429() -> None:
    """6. 20 turns per minute allowed; 21st turn returns 429 with Retry-After."""
    citizen_id = 999
    # Clear any previous test entries
    voice_api_module._citizen_voice_turns[citizen_id] = []

    # First 20 calls succeed
    for _ in range(20):
        voice_api_module.check_voice_rate_limit(citizen_id)

    # 21st call must raise HTTPException(429) with Retry-After header
    with pytest.raises(HTTPException) as exc_info:
        voice_api_module.check_voice_rate_limit(citizen_id)

    assert exc_info.value.status_code == 429
    assert "Retry-After" in exc_info.value.headers
    assert int(exc_info.value.headers["Retry-After"]) > 0


class FailingSTT(STTProvider):
    async def transcribe(self, audio_bytes: bytes, filename: str = "audio.wav", lang: str | None = None, mock_transcript: str | None = None) -> str:
        raise VoiceError(code="STT_FAILED", message="Simulated STT failure")


class FailingTTS(TTSProvider):
    async def synthesize(self, text: str, lang: str | None = None) -> str:
        raise VoiceError(code="TTS_FAILED", message="Simulated TTS failure")


@pytest.mark.asyncio
async def test_stt_failure_in_live_mode_returns_stt_failed_and_ignores_mock_transcript() -> None:
    """1. STT failure in live mode returns HTTP 200 with error_code STT_FAILED, localized message, no assist call, and ignores mock_transcript."""
    await reset_database()
    token = generate_citizen_token(1)

    # Save original voice_service
    orig_voice_service = voice_api_module.voice_service

    # Create live service with FailingSTT
    live_settings = Settings(MOCK_VOICE=False, SARVAM_API_KEY="test-key")
    custom_voice_service = VoiceService(
        settings=live_settings,
        stt_provider=FailingSTT(),
        tts_provider=MockTTS(),
    )
    voice_api_module.voice_service = custom_voice_service

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            valid_wav = generate_mock_wav_bytes()

            # Attempt turn with mock_transcript; because MOCK_VOICE=false, mock_transcript MUST be ignored!
            res = await client.post(
                "/api/v1/voice/turn",
                data={
                    "citizen_id": 1,
                    "lang": "hi",
                    "mock_transcript": "Apply for senior pension",
                },
                files={"file": ("audio.wav", valid_wav, "audio/wav")},
                headers={"X-Citizen-Token": token},
            )

            assert res.status_code == 200
            data = res.json()
            assert data["error_code"] == "STT_FAILED"
            assert data["transcript"] == ""
            # Must return localized message from i18n catalog
            assert "क्षमा करें" in data["reply_text"]
    finally:
        voice_api_module.voice_service = orig_voice_service


@pytest.mark.asyncio
async def test_tts_failure_returns_empty_audio_and_tts_error() -> None:
    """1. TTS failure returns empty audio plus tts_error='TTS_FAILED' and still returns reply_text."""
    await reset_database()
    token = generate_citizen_token(1)

    orig_voice_service = voice_api_module.voice_service

    live_settings = Settings(MOCK_VOICE=False, SARVAM_API_KEY="test-key")
    custom_voice_service = VoiceService(
        settings=live_settings,
        stt_provider=MockSTT(),
        tts_provider=FailingTTS(),
    )
    voice_api_module.voice_service = custom_voice_service

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            valid_wav = generate_mock_wav_bytes()

            res = await client.post(
                "/api/v1/voice/turn",
                data={"citizen_id": 1, "lang": "en"},
                files={"file": ("pension.wav", valid_wav, "audio/wav")},
                headers={"X-Citizen-Token": token},
            )

            assert res.status_code == 200
            data = res.json()
            assert data["audio_base64"] == ""
            assert data["tts_error"] == "TTS_FAILED"
            assert data["reply_text"] != ""
            assert "senior pension" in data["transcript"].lower()
    finally:
        voice_api_module.voice_service = orig_voice_service


@pytest.mark.asyncio
async def test_health_deps_requires_officer_key_and_leaks_no_secrets() -> None:
    """7. GET /api/v1/health/deps returns 401 without officer key and leaks no API key values."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthorized without officer key -> 401
        res_401 = await client.get("/api/v1/health/deps")
        assert res_401.status_code == 401

        # 2. Authorized with officer key -> 200
        res_200 = await client.get("/api/v1/health/deps", headers=OFFICER_HEADERS)
        assert res_200.status_code == 200
        data = res_200.json()

        assert "mock_voice" in data
        assert "demo_mode" in data
        assert "configured_models" in data
        assert "GEMINI_MODEL" in data["configured_models"]
        assert "SARVAM_STT_MODEL" in data["configured_models"]
        assert "SARVAM_TTS_MODEL" in data["configured_models"]

        assert "api_keys_set" in data
        for k, v in data["api_keys_set"].items():
            assert isinstance(v, bool), f"{k} value must be a boolean, got {type(v)}"

        assert "supported_languages" in data
        assert "en" in data["supported_languages"]
        assert "kn" in data["supported_languages"]

        assert "installed_versions" in data
        assert "sarvamai" in data["installed_versions"]
        assert "google-genai" in data["installed_versions"]

        # Ensure no key secrets leak in response body
        raw_text = res_200.text
        assert settings.OFFICER_API_KEY not in raw_text
        assert settings.CITIZEN_TOKEN_SECRET not in raw_text
