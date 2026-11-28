"""Live integration smoke tests for Google Gemini and Sarvam AI APIs.

Marked with @pytest.mark.live. Skipped by default unless GEMINI_API_KEY and
SARVAM_API_KEY are configured in the environment and DEMO_MODE=false.
"""

from __future__ import annotations

import base64
import io
import time

import pytest

from app.core.config import get_settings

settings = get_settings()

# 1. Skip entire module at collection time unless live credentials are configured and not demo mode
if not (settings.GEMINI_API_KEY and settings.SARVAM_API_KEY and not settings.DEMO_MODE):
    pytest.skip(
        "Requires live GEMINI_API_KEY and SARVAM_API_KEY with DEMO_MODE=false",
        allow_module_level=True,
    )

# 2. Safely import Pillow: if missing, skip instead of raising ModuleNotFoundError
PIL = pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402

from sqlalchemy import select  # noqa: E402

from app.db.session import async_session_maker  # noqa: E402
from app.models.entities import Citizen  # noqa: E402
from app.services.assist_service import AssistService  # noqa: E402
from app.services.doc_verifier import extract_document_fields  # noqa: E402
from app.voice.providers import SarvamSTT, SarvamTTS  # noqa: E402


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_gemini_document_extraction() -> None:
    """Generate a synthetic Income Certificate PNG with Pillow and verify real Gemini extraction."""
    img = Image.new("RGB", (600, 320), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Render simulated official certificate text
    draw.text((40, 30), "GOVERNMENT OF KARNATAKA - REVENUE DEPARTMENT", fill=(0, 0, 0))
    draw.text((40, 70), "INCOME AND ASSET CERTIFICATE", fill=(0, 0, 0))
    draw.text((40, 110), "Name of Applicant: Aarav Gowda", fill=(0, 0, 0))
    draw.text((40, 150), "Annual Family Income: Rs. 120,000/-", fill=(0, 0, 0))
    draw.text((40, 190), "Date of Issue: 2024-04-10", fill=(0, 0, 0))
    draw.text((40, 230), "Valid Till: 2027-03-31", fill=(0, 0, 0))
    draw.text((40, 270), "Certificate No: KA-INC-2024-91823", fill=(0, 0, 0))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    result = await extract_document_fields(
        file_bytes=png_bytes,
        doc_type="income",
        filename="income_cert.png",
    )

    assert result["is_legible"] is True
    fields = result["fields"]
    assert "annual_income" in fields, "Missing annual_income canonical field"
    income_val = fields["annual_income"]
    assert isinstance(income_val, (int, float)) and income_val > 0
    assert "issue_date" in fields, "Missing issue_date canonical field"


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_assist_turn() -> None:
    """Execute one live assist conversation turn with Gemini function-calling."""
    async with async_session_maker() as db:
        res = await db.execute(select(Citizen).where(Citizen.id == 1))
        aarav = res.scalar_one_or_none()
        assert aarav is not None

        service = AssistService()
        turn_result = await service.process_turn(
            db=db,
            citizen=aarav,
            message="What welfare benefit schemes am I eligible for?",
            lang="en",
            session_id=None,
        )

        assert turn_result["mode"] == "live", f"Expected live mode, got {turn_result['mode']}"
        assert turn_result["reply"] and len(turn_result["reply"].strip()) > 0
        assert turn_result["session_id"]


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_tts_stt_round_trip() -> None:
    """TTS -> STT round trip: synthesize in English and Hindi, transcribe, assert keywords and SLA."""
    test_cases = [
        ("en", "What schemes are available for me", ["scheme", "available"]),
        ("hi", "मेरे लिए कौन सी योजनाएं उपलब्ध हैं", ["योजना", "उपलब्ध"]),
    ]

    tts = SarvamTTS(settings=settings)
    stt = SarvamSTT(settings=settings)

    for lang, text_input, expected_keywords in test_cases:
        t0 = time.perf_counter()

        # 1. Synthesize audio
        audio_b64 = await tts.synthesize(text=text_input, lang=lang)
        assert audio_b64 and len(audio_b64) > 100
        audio_bytes = base64.b64decode(audio_b64)

        # 2. Transcribe back via STT
        transcript = await stt.transcribe(
            audio_bytes=audio_bytes,
            filename=f"test_{lang}.wav",
            lang=lang,
        )

        duration = time.perf_counter() - t0
        print(f"\n[LIVE TEST] TTS->STT ({lang}) completed in {duration:.2f}s: '{transcript}'")

        assert duration <= 8.0, f"Round-trip latency {duration:.2f}s exceeded 8.0s limit"
        assert transcript and len(transcript.strip()) > 0

        # Assert at least one expected keyword is recognized
        lower_transcript = transcript.lower()
        matched = any(kw.lower() in lower_transcript for kw in expected_keywords)
        assert matched, f"None of keywords {expected_keywords} matched in transcript: '{transcript}'"
