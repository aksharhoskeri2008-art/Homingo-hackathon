"""End-to-end Day 1-4 milestone verification suite (no browser interaction required).

Verifies:
1. App startup/lifespan and health endpoints (`GET /health`, `/api/v1/health/live`, `/health/ready`)
   while keeping the main development database untouched.
2. Core citizen & government-office workflows (create citizen, OTP auth, consent, document vault upload,
   application submission, officer login, queue inspection, statutory status update, notifications,
   and healthcare appointment booking/cancellation).
3. Voice & audio processing pipeline (`POST /api/v1/voice/turn` and WebSocket `/api/v1/voice/ws`) with
   both valid audio and invalid/malformed inputs confirming graceful structured error handling (never 500).
"""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import io
import math
from pathlib import Path
import struct
from unittest.mock import AsyncMock, patch
import uuid
import wave

import httpx
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import app.db.session as db_session
from app.main import app
from app.voice.providers import VoiceError


def _make_wav_bytes(duration_ms: int = 300, freq: float = 440.0) -> bytes:
    """Create a valid 16kHz mono 16-bit PCM WAV file in memory."""
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    frames = bytearray()
    for i in range(num_samples):
        val = int(16000.0 * math.sin(2.0 * math.pi * freq * (i / sample_rate)))
        frames.extend(struct.pack("<h", max(-32768, min(32767, val))))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _make_pcm_bytes(duration_ms: int = 300, amplitude: float = 16000.0) -> bytes:
    """Create raw 16kHz mono 16-bit PCM bytes (without WAV header) for WebSocket streaming."""
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    frames = bytearray()
    for i in range(num_samples):
        val = int(amplitude * math.sin(2.0 * math.pi * 440.0 * (i / sample_rate)))
        frames.extend(struct.pack("<h", max(-32768, min(32767, val))))
    return bytes(frames)


def _minimal_png_bytes() -> bytes:
    """Return a valid minimal 1x1 PNG byte stream."""
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    )


# ==============================================================================
# 1. APP STARTUP, ISOLATED TEST DB & HEALTH PROBES
# ==============================================================================


def test_app_startup_and_isolated_db() -> None:
    """App lifespan starts cleanly and uses isolated temporary test DB rather than dev gov_ai.db."""
    db_path = Path(str(db_session.engine.url.database or ""))
    assert db_path.name == "test_session_gov_ai.db", f"Expected isolated test DB, got {db_session.engine.url}"
    assert "govai_test_" in str(db_session.engine.url)

    with TestClient(app) as client:
        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json() == {"status": "ok", "db": "connected"}

        r_live = client.get("/api/v1/health/live")
        assert r_live.status_code == 200
        assert r_live.json() == {"status": "live"}

        r_ready = client.get("/health/ready")
        assert r_ready.status_code == 200
        ready_data = r_ready.json()
        assert ready_data["status"] == "ready"
        assert ready_data["database"] == "connected"


@pytest.mark.asyncio
async def test_health_endpoint_async_ok() -> None:
    """Verify GET /health and GET /api/v1/health return 200 OK with DB connectivity status."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/health", "/api/v1/health"):
            res = await client.get(path)
            assert res.status_code == 200
            assert res.json() == {"status": "ok", "db": "connected"}
            assert "X-Request-ID" in res.headers


# ==============================================================================
# 2. CORE CRUD & GOVERNMENT-OFFICE END-TO-END WORKFLOW (DAYS 1-4)
# ==============================================================================


@pytest.mark.asyncio
async def test_citizen_and_officer_workflow_end_to_end() -> None:
    """Create citizen -> OTP auth -> upload docs -> apply -> officer review & update -> notification -> healthcare."""
    unique_suffix = uuid.uuid4().hex[:6]
    # Unique valid Indian mobile number starting with 8
    phone = f"89{int(unique_suffix, 16) % 100000000:08d}"

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 1. Create Citizen (CRUD Create)
        r_create = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Kiran Kulkarni",
                "phone": phone,
                "pincode": "560001",
                "preferred_lang": "en",
            },
        )
        assert r_create.status_code == 201, r_create.text
        citizen_data = r_create.json()
        citizen_id = citizen_data["id"]
        # Phone must be masked in CitizenOut
        assert "XXXXXX" in citizen_data["phone"]

        # 2. Request & Verify OTP -> Citizen Token
        r_otp_req = await client.post("/api/v1/auth/otp/request", json={"phone": phone})
        assert r_otp_req.status_code == 200
        assert r_otp_req.json() == {"status": "sent"}

        r_otp_ver = await client.post("/api/v1/auth/otp/verify", json={"phone": phone, "otp": "123456"})
        assert r_otp_ver.status_code == 200, r_otp_ver.text
        auth_data = r_otp_ver.json()
        citizen_headers = {"X-Citizen-Token": auth_data["token"]}
        assert auth_data["citizen_id"] == citizen_id

        # 3. Record consent for shop & healthcare domains
        for purpose in ("shop", "healthcare"):
            r_consent = await client.post(
                f"/api/v1/citizens/{citizen_id}/consent",
                headers=citizen_headers,
                json={"purpose": purpose},
            )
            assert r_consent.status_code == 201, r_consent.text

        # 4. Upload Aadhaar and Shop Lease into CitizenVault (offline extraction mock)
        png_bytes = _minimal_png_bytes()
        doc_ids: list[int] = []

        async def _fake_extract(file_bytes: bytes, doc_type: str, **kwargs):
            if doc_type == "aadhaar":
                return {
                    "fields": {
                        "id_last4": "8899",
                        "name": "Kiran Kulkarni",
                        "dob": "1992-03-10",
                        "gender": "M",
                        "pincode": "560001",
                    },
                    "confidence": 0.98,
                    "is_legible": True,
                    "warnings": [],
                    "source": "mock",
                }
            return {
                "fields": {
                    "shop_address": "14 MG Road, Bengaluru",
                    "area_sqft": 240,
                    "lease_valid_till": "2028-12-31",
                    "owner_name": "Kiran Kulkarni",
                },
                "confidence": 0.97,
                "is_legible": True,
                "warnings": [],
                "source": "mock",
            }

        with patch("app.services.vault_service.extract_document_fields", side_effect=_fake_extract):
            for doc_type in ("aadhaar", "shop_lease"):
                r_doc = await client.post(
                    "/api/v1/documents/verify",
                    headers=citizen_headers,
                    data={"citizen_id": str(citizen_id), "doc_type": doc_type},
                    files={"file": (f"{doc_type}_{unique_suffix}.png", png_bytes, "image/png")},
                )
                assert r_doc.status_code == 200, r_doc.text
                doc_ids.append(r_doc.json()["id"])

        # Fetch vault and verify docs attached
        r_vault = await client.get(f"/api/v1/citizens/{citizen_id}/vault", headers=citizen_headers)
        assert r_vault.status_code == 200
        assert len(r_vault.json()["documents"]) >= 2

        # 5. Submit shop registration (self-declared inputs route to OFFICER_REVIEW)
        r_app = await client.post(
            "/api/v1/applications",
            headers={**citizen_headers, "Idempotency-Key": f"day14-{unique_suffix}"},
            json={
                "citizen_id": citizen_id,
                "domain": "shop",
                "scheme_code": "MSME_RETAIL_SHOP",
                "form_data": {
                    "shop_name": "Kulkarni Provisions",
                    "employee_count": 4,
                    "commercial_zone": True,
                },
                "vault_doc_ids": doc_ids,
            },
        )
        assert r_app.status_code == 201, r_app.text
        app_data = r_app.json()
        ref_no = app_data["ref_no"]
        assert app_data["status"] == "OFFICER_REVIEW"

        # Fetch application status (CRUD Read)
        r_get_app = await client.get(f"/api/v1/applications/{ref_no}", headers=citizen_headers)
        assert r_get_app.status_code == 200
        assert r_get_app.json()["ref_no"] == ref_no

        # 6. Officer Login & Review Queue Inspection
        r_off_login = await client.post(
            "/api/v1/officer/login",
            json={"name": "Officer K. Raman", "password": "dev-officer-password"},
        )
        assert r_off_login.status_code == 200, r_off_login.text
        officer_headers = {"X-Officer-Token": r_off_login.json()["token"]}

        r_queue = await client.get("/api/v1/officer/queue?status=OFFICER_REVIEW&limit=100", headers=officer_headers)
        assert r_queue.status_code == 200
        assert any(item["ref_no"] == ref_no for item in r_queue.json()["items"])

        # 7. Officer Updates Status -> APPROVED (CRUD Update)
        r_decision = await client.post(
            f"/api/v1/officer/applications/{ref_no}/decision",
            headers=officer_headers,
            json={
                "action": "APPROVE",
                "remarks": "Verified retail shop lease and fire safety declaration",
                "officer_id": "K. Raman",
            },
        )
        assert r_decision.status_code == 200, r_decision.text
        assert r_decision.json()["status"] == "APPROVED"

        # Confirm citizen sees updated status & notification
        r_app_updated = await client.get(f"/api/v1/applications/{ref_no}", headers=citizen_headers)
        assert r_app_updated.status_code == 200
        assert r_app_updated.json()["status"] == "APPROVED"

        r_notif = await client.get(f"/api/v1/citizens/{citizen_id}/notifications", headers=citizen_headers)
        assert r_notif.status_code == 200
        assert r_notif.json()["total"] >= 1

        # 8. Healthcare Discovery -> Booking -> Cancellation
        r_fac = await client.get(
            "/api/v1/healthcare/facilities?pincode=560001&specialty=general_medicine",
            headers=citizen_headers,
        )
        assert r_fac.status_code == 200
        facilities = r_fac.json()
        assert len(facilities) > 0
        min_cancel_time = datetime.now(timezone.utc) + timedelta(hours=3)
        cancellable_slots = [
            s
            for fac in facilities
            for s in fac.get("next_available_slots", [])
            if datetime.fromisoformat(s["slot_time"].replace("Z", "+00:00")) > min_cancel_time
        ]
        slot_id = (cancellable_slots[0] if cancellable_slots else facilities[0]["next_available_slots"][-1])["id"]

        r_book = await client.post(
            "/api/v1/healthcare/appointments",
            headers={**citizen_headers, "Idempotency-Key": f"hc-{unique_suffix}"},
            json={"citizen_id": citizen_id, "slot_id": slot_id, "specialty": "general_medicine"},
        )
        assert r_book.status_code == 201, r_book.text
        apt_ref = r_book.json()["ref_no"]
        assert r_book.json()["status"] == "BOOKED"

        r_cancel = await client.post(
            f"/api/v1/healthcare/appointments/{apt_ref}/cancel",
            headers=citizen_headers,
        )
        assert r_cancel.status_code == 200
        assert r_cancel.json()["status"] == "CANCELLED"


# ==============================================================================
# 3. VOICE & AUDIO PIPELINE (VALID + INVALID INPUTS -> GRACEFUL ERRORS)
# ==============================================================================


@pytest.mark.asyncio
async def test_voice_http_pipeline_valid_and_invalid_inputs() -> None:
    """Verify valid audio succeeds offline and invalid/failing audio returns graceful errors (never 500)."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # Login seeded citizen Aarav (id=1)
        r_login = await client.post("/api/v1/auth/login", json={"phone": "9876543210", "otp": "123456"})
        assert r_login.status_code == 200
        cid = r_login.json()["citizen_id"]
        headers = {"X-Citizen-Token": r_login.json()["token"]}

        # A. Valid WAV upload with offline MockSTT / MockTTS
        wav_bytes = _make_wav_bytes()
        r_valid = await client.post(
            "/api/v1/voice/turn",
            headers=headers,
            data={
                "citizen_id": str(cid),
                "lang": "en",
                "mock_transcript": "check my schemes",
            },
            files={"file": ("query.wav", wav_bytes, "audio/wav")},
        )
        assert r_valid.status_code == 200, r_valid.text
        vdata = r_valid.json()
        assert vdata["transcript"] == "check my schemes"
        assert len(vdata["reply_text"]) > 0
        assert vdata["audio_format"] == "wav"
        assert len(vdata["audio_base64"]) > 0
        # Audio payload decodes to valid RIFF/WAVE bytes
        decoded_audio = base64.b64decode(vdata["audio_base64"])
        assert decoded_audio[:4] == b"RIFF" and decoded_audio[8:12] == b"WAVE"

        # B. Empty audio file -> 400 Bad Request with structured error
        r_empty = await client.post(
            "/api/v1/voice/turn",
            headers=headers,
            data={"citizen_id": str(cid), "lang": "en"},
            files={"file": ("empty.wav", b"", "audio/wav")},
        )
        assert r_empty.status_code == 400
        empty_err = r_empty.json()
        assert empty_err["error"]["code"] == "BAD_REQUEST"
        assert "empty" in empty_err["detail"].lower()

        # C. Unsupported MIME type -> 415 Unsupported Media Type with structured error
        r_mime = await client.post(
            "/api/v1/voice/turn",
            headers=headers,
            data={"citizen_id": str(cid), "lang": "en"},
            files={"file": ("notes.txt", b"hello world text", "text/plain")},
        )
        assert r_mime.status_code == 415
        mime_err = r_mime.json()
        assert mime_err["error"]["code"] == "UNSUPPORTED_MEDIA_TYPE"
        assert "unsupported audio type" in mime_err["detail"].lower()

        # D. Spoofed magic bytes (declared audio/wav, actually garbage) -> 415 Unsupported Media Type
        r_spoof = await client.post(
            "/api/v1/voice/turn",
            headers=headers,
            data={"citizen_id": str(cid), "lang": "en"},
            files={"file": ("fake.wav", b"NOT_A_VALID_RIFF_HEADER_PAYLOAD", "audio/wav")},
        )
        assert r_spoof.status_code == 415
        assert "magic bytes" in r_spoof.json()["detail"].lower()

        # E. Mocked STT failure -> 200 OK with graceful STT_FAILED error_code & localized prompt (no 500)
        with patch(
            "app.api.v1.voice.voice_service.speech_to_text",
            new=AsyncMock(side_effect=VoiceError(code="STT_FAILED", message="Upstream STT offline")),
        ):
            r_stt_fail = await client.post(
                "/api/v1/voice/turn",
                headers=headers,
                data={"citizen_id": str(cid), "lang": "en"},
                files={"file": ("valid.wav", wav_bytes, "audio/wav")},
            )
            assert r_stt_fail.status_code == 200
            stt_data = r_stt_fail.json()
            assert stt_data["error_code"] == "STT_FAILED"
            assert stt_data["transcript"] == ""
            assert len(stt_data["reply_text"]) > 0


def test_voice_websocket_valid_and_invalid_inputs() -> None:
    """Verify WebSocket /api/v1/voice/ws handles valid audio turns and invalid payloads gracefully."""
    with TestClient(app) as client:
        r_login = client.post("/api/v1/auth/login", json={"phone": "9876543210", "otp": "123456"})
        assert r_login.status_code == 200
        token = r_login.json()["token"]

        # 1. Token in query string is rejected cleanly with 4401 (never crashes)
        with pytest.raises(WebSocketDisconnect) as exc_q:
            with client.websocket_connect(f"/api/v1/voice/ws?token={token}") as ws_q:
                err_frame = ws_q.receive_json()
                assert err_frame["type"] == "error"
                assert err_frame["code"] == "AUTH_FAILED"
                ws_q.receive_json()
        assert exc_q.value.code == 4401

        # 2. Valid auth + PCM speech & silence frames -> full turn_complete
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": token, "lang": "en"})
            ready_evt = ws.receive_json()
            assert ready_evt["type"] == "ready"

            # Malformed JSON mid-session returns error event without dropping session
            ws.send_text("{not-valid-json")
            bad_json_evt = ws.receive_json()
            assert bad_json_evt["type"] == "error"

            # Stream speech + silence PCM frames to trigger voice turn
            ws.send_bytes(_make_pcm_bytes(300, amplitude=16000.0))
            ws.send_bytes(_make_pcm_bytes(600, amplitude=0.0))

            events = []
            for _ in range(25):
                evt = ws.receive_json()
                events.append(evt)
                if evt.get("type") == "turn_complete":
                    break

            event_types = [e.get("type") for e in events]
            assert "vad_speech_start" in event_types
            assert "assistant_text" in event_types
            assert "turn_complete" in event_types
