import base64
import io
import wave
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import Citizen


def create_test_wav_bytes() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 1600)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_assist_access_control():
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. No token -> 401
        res = await ac.post("/api/v1/assist", json={"citizen_id": 1, "message": "hello"})
        assert res.status_code == 401

        # 2. Token for citizen 1 accessing citizen 2 -> 403
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 2, "message": "hello"},
        )
        assert res.status_code == 403


@pytest.mark.asyncio
async def test_assist_list_schemes_and_next_step():
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 1, "message": "What schemes are available?", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert "PENSION_SENIOR" in data["reply"] or "POST_MATRIC_MERIT" in data["reply"]
        # Enforce requirement (c): reply must end with a next step
        assert "next step:" in data["reply"].lower()
        assert len(data["suggested_actions"]) > 0
        assert data["application_ref"] is None
        assert "session_id" in data


@pytest.mark.asyncio
async def test_assist_vault_summary_and_missing_docs():
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Check vault
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 1, "message": "Show my vault documents", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert "next step:" in data["reply"].lower()
        assert "aadhaar" in data["reply"].lower()

        # Check eligibility for a scheme with missing docs
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 1, "message": "Am I eligible for POST_MATRIC_MERIT?", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        # Citizen 1 in seed only has aadhaar, so income and marksheet are missing
        assert "missing" in data["reply"].lower()
        assert "next step:" in data["reply"].lower()


@pytest.mark.asyncio
async def test_assist_submission_requires_explicit_confirmation():
    """Enforce requirement (d): require explicit user confirmation before submit_application."""
    await seed_database()

    # Create citizen who has required documents for RATION_BPL
    async with async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone="9111122222",
            pincode="560001",
            preferred_lang="en",
        )
        session.add(citizen)
        await session.commit()
        await session.refresh(citizen)
        c_id = citizen.id

    token = generate_citizen_token(c_id)

    # Upload verified aadhaar and income (both match name Aarav Gowda)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        aadhaar_bytes = b"\x89PNG\r\n\x1a\n_aadhaar_" + str(c_id).encode()
        income_bytes = b"%PDF-1.4_income_" + str(c_id).encode()
        res_v1 = await ac.post(
            "/api/v1/documents/verify",
            headers={"X-Citizen-Token": token},
            data={"citizen_id": str(c_id), "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", aadhaar_bytes, "image/png")},
        )
        assert res_v1.status_code == 200
        res_v2 = await ac.post(
            "/api/v1/documents/verify",
            headers={"X-Citizen-Token": token},
            data={"citizen_id": str(c_id), "doc_type": "income"},
            files={"file": ("income.pdf", income_bytes, "application/pdf")},
        )
        assert res_v2.status_code == 200

        session_id = f"test-session-{c_id}"

        # Turn 1: Citizen says "Apply for RATION_BPL"
        res1 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={
                "citizen_id": c_id,
                "message": "Apply for RATION_BPL",
                "session_id": session_id,
            },
        )
        assert res1.status_code == 200
        data1 = res1.json()
        # CRITICAL: Application must NOT be submitted yet!
        assert data1["application_ref"] is None
        assert "confirm" in data1["reply"].lower() or "yes" in data1["reply"].lower()
        assert "next step:" in data1["reply"].lower()

        # Turn 2: Citizen explicitly confirms "YES"
        res2 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={
                "citizen_id": c_id,
                "message": "YES, please submit",
                "session_id": session_id,
            },
        )
        assert res2.status_code == 200
        data2 = res2.json()
        # Now application must be submitted with valid ref
        assert data2["application_ref"] is not None
        assert data2["application_ref"].startswith("APP-")
        assert "submitted" in data2["reply"].lower()
        assert "next step:" in data2["reply"].lower()


@pytest.mark.asyncio
async def test_assist_language_localization():
    """Enforce requirement (b): respond in citizen's preferred_lang (e.g. Hindi)."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 1, "message": "योजनाएं दिखाएं", "lang": "hi"},
        )
        assert res.status_code == 200
        data = res.json()
        # Should include Hindi next step marker
        assert "अगला कदम:" in data["reply"] or "next step:" in data["reply"].lower()


@pytest.mark.asyncio
async def test_voice_turn_end_to_end():
    """Test POST /api/v1/voice/turn with mock audio pipeline (STT -> assist -> TTS)."""
    await seed_database()
    token = generate_citizen_token(1)
    wav_bytes = create_test_wav_bytes()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/voice/turn",
            headers={"X-Citizen-Token": token},
            data={"citizen_id": "1", "lang": "en"},
            files={"file": ("audio.wav", wav_bytes, "audio/wav")},
        )
        assert res.status_code == 200
        data = res.json()
        assert "transcript" in data
        assert "reply_text" in data
        assert "audio_base64" in data
        assert "next step:" in data["reply_text"].lower()

        # Verify synthesized audio is valid decodable base64
        decoded_audio = base64.b64decode(data["audio_base64"])
        assert len(decoded_audio) > 44  # WAV header is 44 bytes
        assert decoded_audio[:4] == b"RIFF"
        assert decoded_audio[8:12] == b"WAVE"


@pytest.mark.asyncio
async def test_voice_turn_confirmation_workflow():
    """Test voice turn conversational flow across multiple turns including confirmation."""
    await seed_database()

    # Setup citizen with required documents
    async with async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone="9333344444",
            pincode="560001",
            preferred_lang="en",
        )
        session.add(citizen)
        await session.commit()
        await session.refresh(citizen)
        c_id = citizen.id

    token = generate_citizen_token(c_id)
    wav_bytes = create_test_wav_bytes()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Seed vault documents
        aadhaar_bytes = b"\x89PNG\r\n\x1a\n_voice_aadhaar_" + str(c_id).encode()
        income_bytes = b"%PDF-1.4_voice_income_" + str(c_id).encode()
        res_v1 = await ac.post(
            "/api/v1/documents/verify",
            headers={"X-Citizen-Token": token},
            data={"citizen_id": str(c_id), "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", aadhaar_bytes, "image/png")},
        )
        assert res_v1.status_code == 200
        res_v2 = await ac.post(
            "/api/v1/documents/verify",
            headers={"X-Citizen-Token": token},
            data={"citizen_id": str(c_id), "doc_type": "income"},
            files={"file": ("income.pdf", income_bytes, "application/pdf")},
        )
        assert res_v2.status_code == 200

        session_id = f"voice-session-{c_id}"

        # Turn 1: Citizen speaks intention to apply for ration card
        res1 = await ac.post(
            "/api/v1/voice/turn",
            headers={"X-Citizen-Token": token},
            data={
                "citizen_id": str(c_id),
                "session_id": session_id,
                "mock_transcript": "I want to apply for RATION_BPL",
            },
            files={"file": ("ration_query.wav", wav_bytes, "audio/wav")},
        )
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["application_ref"] is None
        assert "confirm" in data1["reply_text"].lower() or "yes" in data1["reply_text"].lower()

        # Turn 2: Citizen speaks confirmation "YES confirm"
        res2 = await ac.post(
            "/api/v1/voice/turn",
            headers={"X-Citizen-Token": token},
            data={
                "citizen_id": str(c_id),
                "session_id": session_id,
                "mock_transcript": "YES confirm and submit",
            },
            files={"file": ("confirm.wav", wav_bytes, "audio/wav")},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["application_ref"] is not None
        assert data2["application_ref"].startswith("APP-")
        assert "submitted" in data2["reply_text"].lower()
