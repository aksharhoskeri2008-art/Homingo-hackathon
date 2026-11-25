"""Tests for call logging, mid-call document upload, post-call summaries, and webhooks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from unittest.mock import AsyncMock, patch

import httpx
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import generate_citizen_token
import app.db.session as db_session
from app.db.seed import reset_database
from app.main import app
from app.models.entities import CallSession, CallTurn, Citizen
from app.services.background import _BACKGROUND_TASKS, shutdown_background_tasks, spawn, wait_for_background_tasks
from app.services.call_sweeper import sweep_idle_sessions
from app.voice.registry import register_active_voice_session, unregister_active_voice_session


@pytest.fixture(autouse=True)
async def ensure_clean_state():
    await reset_database()
    yield
    await shutdown_background_tasks()


@pytest.mark.asyncio
async def test_chat_creates_call_session_and_ordered_turns():
    """A chat conversation creates a CallSession and ordered CallTurns."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "What schemes are available for me?"},
        )
        assert resp.status_code == 200
        data = resp.json()
        sid = data["session_id"]
        assert sid is not None

        # Send follow-up turn
        resp2 = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Check my vault", "session_id": sid},
        )
        assert resp2.status_code == 200

    # Verify database state
    async with db_session.async_session_maker() as db:
        session_obj = await db.get(CallSession, sid)
        assert session_obj is not None
        assert session_obj.status == "ACTIVE"
        assert session_obj.channel == "chat"
        assert session_obj.citizen_id == 1

        turns_res = await db.execute(
            select(CallTurn).where(CallTurn.session_id == sid).order_by(CallTurn.ts.asc())
        )
        turns = turns_res.scalars().all()
        assert len(turns) >= 4  # 2 user turns + 2 assistant turns
        assert turns[0].role == "user"
        assert turns[0].text == "What schemes are available for me?"
        assert turns[1].role == "assistant"
        assert turns[2].role == "user"
        assert turns[2].text == "Check my vault"
        assert turns[3].role == "assistant"


@pytest.mark.asyncio
async def test_pii_stored_masked_in_call_tables_and_summary():
    """PII in user message is masked in call tables, summaries and logs; original never appears."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    raw_message = (
        "My Aadhaar is 1234 5678 9012 and phone is +91 9876543210. "
        "Also my PAN is ABCDE1234F and email is test@gov.in. What is my income?"
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": raw_message},
        )
        assert resp.status_code == 200
        sid = resp.json()["session_id"]

        # End the call session to generate summary
        end_resp = await ac.post(f"/api/v1/calls/{sid}/end", headers=headers)
        assert end_resp.status_code == 200

    await wait_for_background_tasks(timeout=5.0)

    # Inspect call tables
    async with db_session.async_session_maker() as db:
        session_obj = await db.get(CallSession, sid)
        assert session_obj is not None
        assert session_obj.status == "ENDED"
        assert session_obj.summary_status == "DONE"

        turns_res = await db.execute(select(CallTurn).where(CallTurn.session_id == sid))
        turns = turns_res.scalars().all()

        for turn in turns:
            # Original raw PII must never appear
            assert "1234 5678 9012" not in turn.text
            assert "9876543210" not in turn.text
            assert "ABCDE1234F" not in turn.text
            assert "test@gov.in" not in turn.text

        # Masked versions must be present in user turn
        user_turn = next(t for t in turns if t.role == "user")
        assert "XXXX XXXX 9012" in user_turn.text
        assert "XXXXXX3210" in user_turn.text
        assert "[REDACTED_PAN]" in user_turn.text
        assert "[REDACTED_EMAIL]" in user_turn.text

        # Summary must also be free of raw PII
        summary_str = json.dumps(session_obj.summary)
        assert "1234 5678 9012" not in summary_str
        assert "9876543210" not in summary_str
        assert "ABCDE1234F" not in summary_str
        assert "test@gov.in" not in summary_str


@pytest.mark.asyncio
async def test_ending_call_twice_is_idempotent():
    """Ending twice creates one summary and starts no second background summary task."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        chat_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Hello", "lang": "en"},
        )
        sid = chat_resp.json()["session_id"]

        with patch("app.services.call_logger.spawn", wraps=spawn) as mock_spawn:
            # First end
            r1 = await ac.post(f"/api/v1/calls/{sid}/end", headers=headers)
            assert r1.status_code == 200
            assert r1.json()["status"] == "ENDED"

            await wait_for_background_tasks(timeout=5.0)

            # Second end (idempotent)
            r2 = await ac.post(f"/api/v1/calls/{sid}/end", headers=headers)
            assert r2.status_code == 200
            assert r2.json()["status"] == "ENDED"

            # spawn should have only been invoked once for summary generation
            assert mock_spawn.call_count == 1


@pytest.mark.asyncio
async def test_citizen_cannot_read_or_end_another_citizen_call_while_officer_can():
    """Citizen cannot read or end another citizen's call (404), while officer can read it."""
    c1_token = generate_citizen_token(1)
    c2_token = generate_citizen_token(2)
    officer_key = get_settings().OFFICER_API_KEY

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Citizen 1 initiates chat
        chat_resp = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": c1_token},
            json={"citizen_id": 1, "message": "My secret inquiry"},
        )
        sid = chat_resp.json()["session_id"]

        # Citizen 2 tries to GET call details -> 404
        c2_get = await ac.get(f"/api/v1/calls/{sid}", headers={"X-Citizen-Token": c2_token})
        assert c2_get.status_code == 404

        # Citizen 2 tries to END call -> 404
        c2_end = await ac.post(f"/api/v1/calls/{sid}/end", headers={"X-Citizen-Token": c2_token})
        assert c2_end.status_code == 404

        # Citizen 1 can GET and list their own calls
        c1_get = await ac.get(f"/api/v1/calls/{sid}", headers={"X-Citizen-Token": c1_token})
        assert c1_get.status_code == 200
        assert c1_get.json()["id"] == sid

        c1_list = await ac.get("/api/v1/calls", headers={"X-Citizen-Token": c1_token})
        assert c1_list.status_code == 200
        assert any(item["id"] == sid for item in c1_list.json()["items"])

        # Officer can view citizen 1's call
        off_get = await ac.get(f"/api/v1/officer/calls/{sid}", headers={"X-Officer-Key": officer_key})
        assert off_get.status_code == 200
        assert off_get.json()["id"] == sid

        off_list = await ac.get(
            "/api/v1/officer/calls?citizen_id=1&status=ACTIVE",
            headers={"X-Officer-Key": officer_key},
        )
        assert off_list.status_code == 200
        assert any(item["id"] == sid for item in off_list.json()["items"])


@pytest.mark.asyncio
async def test_summary_generation_failure_sets_failed_and_app_keeps_working():
    """Summary generation failure sets summary_status to FAILED and does not crash app."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        chat_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Trigger failure test"},
        )
        sid = chat_resp.json()["session_id"]

        with patch("app.services.call_logger.generate_call_summary", side_effect=RuntimeError("AI model crashed")):
            end_resp = await ac.post(f"/api/v1/calls/{sid}/end", headers=headers)
            assert end_resp.status_code == 200
            await wait_for_background_tasks(timeout=5.0)

        # App continues serving requests normally
        ping = await ac.get("/health")
        assert ping.status_code == 200

    async with db_session.async_session_maker() as db:
        session_obj = await db.get(CallSession, sid)
        assert session_obj is not None
        assert session_obj.status == "ENDED"
        assert session_obj.summary_status == "FAILED"


@pytest.mark.asyncio
async def test_idle_sweeper_ends_session_after_interval():
    """Idle sweeper transitions stale active sessions to ENDED with end_reason='idle'."""
    async with db_session.async_session_maker() as db:
        citizen = await db.get(Citizen, 1)
        # Create an idle session 45 minutes old
        stale_time = datetime.now(timezone.utc) - timedelta(minutes=45)
        stale_session = CallSession(
            id="test-stale-idle-001",
            citizen_id=citizen.id,
            channel="voice",
            lang="en",
            started_at=stale_time,
            last_activity_at=stale_time,
            status="ACTIVE",
            latency_stats={},
            summary_status="NONE",
            webhook_status="NONE",
        )
        db.add(stale_session)
        await db.commit()

    # Run sweeper step with 30 min idle threshold
    await sweep_idle_sessions(idle_minutes=30)

    await wait_for_background_tasks(timeout=5.0)

    async with db_session.async_session_maker() as db:
        session_obj = await db.get(CallSession, "test-stale-idle-001")
        assert session_obj.status == "ENDED"
        assert session_obj.end_reason == "idle"
        assert session_obj.summary_status in ("DONE", "FAILED")


@pytest.mark.asyncio
async def test_mid_call_upload_missing_docs_sets_pending_confirmation_and_submits():
    """Mid-call upload for a MISSING_DOCS scheme returns eligibility message, sets pending_confirmation, and confirms on YES."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Start a chat turn asking about Post-Matric Merit scholarship
        chat_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Am I eligible for POST_MATRIC_MERIT?", "lang": "en"},
        )
        sid = chat_resp.json()["session_id"]

        # Upload the required marksheet mid-call
        pdf_bytes = b"%PDF-1.4 sample marksheet with score 85% passed in 2024"
        files = {
            "file": ("marksheet.pdf", pdf_bytes, "application/pdf"),
        }
        data = {
            "doc_type": "marksheet",
        }

        # Mock document verifier extraction
        mock_extracted = {
            "name": "Aarav Gowda",
            "student_name": "Aarav Gowda",
            "roll_no": "KA-10293",
            "percentage": 85.0,
            "passing_year": 2024,
            "institution": "Bangalore University",
            "status": "PASS",
        }

        with patch("app.services.vault_service.extract_document_fields", new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = {
                "fields": mock_extracted,
                "confidence": 0.98,
                "is_legible": True,
                "warnings": [],
                "source": "live",
            }
            upload_resp = await ac.post(
                f"/api/v1/voice/sessions/{sid}/documents",
                headers=headers,
                data=data,
                files=files,
            )

        assert upload_resp.status_code == 200
        up_data = upload_resp.json()
        assert up_data["verification_result"]["status"] == "VERIFIED"
        assert up_data["eligibility_snapshot"]["is_eligible"] is True
        assert "eligible for" in up_data["message"]
        assert "submit" in up_data["message"].lower()

        # Check turn was logged with system_event
        async with db_session.async_session_maker() as db:
            turns = (
                await db.execute(
                    select(CallTurn).where(CallTurn.session_id == sid, CallTurn.source == "system_event")
                )
            ).scalars().all()
            assert len(turns) >= 1
            assert "eligible" in turns[0].text

        # Now citizen says "yes" in the same session -> submits application!
        yes_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "yes", "session_id": sid},
        )
        assert yes_resp.status_code == 200
        yes_data = yes_resp.json()
        assert yes_data["application_ref"] is not None
        assert yes_data["application_ref"].startswith("APP-")


@pytest.mark.asyncio
async def test_mid_call_upload_needs_review_gives_officer_message_no_pending_confirmation():
    """NEEDS_REVIEW upload gives officer-verification message and does NOT set pending_confirmation."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        chat_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Hello", "lang": "en"},
        )
        sid = chat_resp.json()["session_id"]

        pdf_bytes = b"%PDF-1.4 corrupted document"
        files = {"file": ("income.pdf", pdf_bytes, "application/pdf")}
        data = {"doc_type": "income"}

        mock_extracted = {
            "name": "Different Name",
            "certificate_no": "KA-INC-999",
            "annual_income": 95000,
            "issuer": "Tahsildar",
        }
        # Name mismatch and warnings force NEEDS_REVIEW
        with patch("app.services.vault_service.extract_document_fields", new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = {
                "fields": mock_extracted,
                "confidence": 0.85,
                "is_legible": True,
                "warnings": ["Low quality image"],
                "source": "live",
            }
            upload_resp = await ac.post(
                f"/api/v1/voice/sessions/{sid}/documents",
                headers=headers,
                data=data,
                files=files,
            )

        assert upload_resp.status_code == 200
        res = upload_resp.json()
        assert res["verification_result"]["status"] == "NEEDS_REVIEW"
        assert "officer verification" in res["message"].lower()

        # Citizen saying "yes" does NOT submit because pending_confirmation was not set
        yes_resp = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "yes", "session_id": sid},
        )
        assert yes_resp.status_code == 200
        assert yes_resp.json()["application_ref"] is None


@pytest.mark.asyncio
async def test_mid_call_upload_rejected_for_other_citizen_or_ended_session():
    """An upload to another citizen's session (404) or an ended session (409) is rejected."""
    c1_token = generate_citizen_token(1)
    c2_token = generate_citizen_token(2)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        chat = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": c1_token},
            json={"citizen_id": 1, "message": "Start call"},
        )
        sid = chat.json()["session_id"]

        files = {"file": ("doc.pdf", b"%PDF-1.4 test", "application/pdf")}
        data = {"doc_type": "domicile"}

        # Citizen 2 attempts upload to citizen 1's call -> 404
        r_other = await ac.post(
            f"/api/v1/voice/sessions/{sid}/documents",
            headers={"X-Citizen-Token": c2_token},
            data=data,
            files=files,
        )
        assert r_other.status_code == 404

        # End citizen 1's call
        await ac.post(f"/api/v1/calls/{sid}/end", headers={"X-Citizen-Token": c1_token})

        # Upload to ended session -> 409
        files2 = {"file": ("doc.pdf", b"%PDF-1.4 test", "application/pdf")}
        r_ended = await ac.post(
            f"/api/v1/voice/sessions/{sid}/documents",
            headers={"X-Citizen-Token": c1_token},
            data=data,
            files=files2,
        )
        assert r_ended.status_code == 409


@pytest.mark.asyncio
async def test_active_ws_push_events_delivered_and_closed_ignored():
    """Active WebSocket receives push events; closed connection errors are ignored cleanly."""
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        chat = await ac.post(
            "/api/v1/assist",
            headers=headers,
            json={"citizen_id": 1, "message": "Voice test"},
        )
        sid = chat.json()["session_id"]

        # Register mock voice handler
        mock_handler = AsyncMock()
        register_active_voice_session(sid, mock_handler)

        pdf_bytes = b"%PDF-1.4 sample income certificate"
        files = {"file": ("income.pdf", pdf_bytes, "application/pdf")}
        data = {"doc_type": "income"}

        mock_extracted = {
            "name": "Aarav Gowda",
            "certificate_no": "KA-INC-123",
            "annual_income": 80000,
            "issuer": "Tahsildar",
        }
        with patch("app.services.vault_service.extract_document_fields", new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = {
                "fields": mock_extracted,
                "confidence": 0.95,
                "is_legible": True,
                "warnings": [],
                "source": "live",
            }
            up_resp = await ac.post(
                f"/api/v1/voice/sessions/{sid}/documents",
                headers=headers,
                data=data,
                files=files,
            )

        assert up_resp.status_code == 200
        assert up_resp.json()["pushed_to_voice"] is True
        assert mock_handler.send_event.call_count == 1
        assert mock_handler.push_voice_message.call_count == 1

        # Now test broken/closed connection raising exception: should not fail endpoint
        broken_handler = AsyncMock()
        broken_handler.send_event.side_effect = ConnectionResetError("Socket closed")
        register_active_voice_session(sid, broken_handler)

        files2 = {"file": ("income.pdf", pdf_bytes, "application/pdf")}
        with patch("app.services.vault_service.extract_document_fields", new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = {
                "fields": mock_extracted,
                "confidence": 0.95,
                "is_legible": True,
                "warnings": [],
                "source": "live",
            }
            up_resp2 = await ac.post(
                f"/api/v1/voice/sessions/{sid}/documents",
                headers=headers,
                data=data,
                files=files2,
            )

        assert up_resp2.status_code == 200
        unregister_active_voice_session(sid)


@pytest.mark.asyncio
async def test_webhook_delivery_signature_retries_and_ssrf():
    """Webhook verifies signature, retries on 500 up to 3 times, succeeds, or gives up, and enforces SSRF."""
    from app.services.webhook_service import deliver_webhook, is_safe_webhook_url

    secret = "test-webhook-secret-xyz"

    # 1. SSRF Protection checks
    # In production (demo_mode=False): HTTP rejected, loopback & private IPs rejected
    assert is_safe_webhook_url("http://external.gov.in/webhook", demo_mode=False) is False
    assert is_safe_webhook_url("https://127.0.0.1:8000/webhook", demo_mode=False) is False
    assert is_safe_webhook_url("https://10.0.0.5/webhook", demo_mode=False) is False
    assert is_safe_webhook_url("https://192.168.1.1/webhook", demo_mode=False) is False

    # In demo mode: local HTTP permitted
    assert is_safe_webhook_url("http://localhost:8000/webhook", demo_mode=True) is True
    assert is_safe_webhook_url("http://127.0.0.1:8000/webhook", demo_mode=True) is True

    # 2. Test signature and retry on 500 succeeding on 3rd attempt
    sid = "test-webhook-call-001"
    async with db_session.async_session_maker() as db:
        sess = CallSession(
            id=sid,
            citizen_id=1,
            channel="voice",
            lang="en",
            status="ENDED",
            summary={"intent": "General Inquiry", "turn_count": 2},
            summary_status="DONE",
            webhook_status="PENDING",
            latency_stats={},
        )
        db.add(sess)
        await db.commit()

    captured_headers: dict = {}
    captured_body: bytes = b""

    class MockAsyncClient:
        def __init__(self, *args, **kwargs):
            self.attempts = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, content, headers):
            nonlocal captured_headers, captured_body
            captured_headers = headers
            captured_body = content
            MockAsyncClient.call_count += 1
            if MockAsyncClient.call_count < 3:
                # Return 500 for first 2 attempts
                return httpx.Response(status_code=500, request=httpx.Request("POST", url))
            return httpx.Response(status_code=200, request=httpx.Request("POST", url))

    MockAsyncClient.call_count = 0
    mock_settings = get_settings().model_copy(
        update={
            "WEBHOOK_URL": "http://localhost:9000/hook",
            "WEBHOOK_SECRET": secret,
        }
    )

    with (
        patch("app.services.webhook_service.get_settings", return_value=mock_settings),
        patch("app.services.webhook_service.httpx.AsyncClient", MockAsyncClient),
        patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep,
    ):
        result = await deliver_webhook(sid)
        assert result is True
        assert MockAsyncClient.call_count == 3
        assert mock_sleep.call_count == 2  # slept twice before 3rd attempt

        # Verify signature
        ts = captured_headers["X-GovAI-Timestamp"]
        sig_header = captured_headers["X-GovAI-Signature"]
        expected_sig = "sha256=" + hmac.new(
            secret.encode("utf-8"),
            f"{ts}.".encode("utf-8") + captured_body,
            hashlib.sha256,
        ).hexdigest()
        assert sig_header == expected_sig

    async with db_session.async_session_maker() as db:
        updated = await db.get(CallSession, sid)
        assert updated.webhook_status == "DELIVERED"

    # 3. Test gives up after 3 attempts on continuous 500
    MockAsyncClient.call_count = 0

    class FailingClient(MockAsyncClient):
        async def post(self, url, content, headers):
            FailingClient.call_count += 1
            return httpx.Response(status_code=500, request=httpx.Request("POST", url))

    FailingClient.call_count = 0

    with (
        patch("app.services.webhook_service.get_settings", return_value=mock_settings),
        patch("app.services.webhook_service.httpx.AsyncClient", FailingClient),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):
        result2 = await deliver_webhook(sid)
        assert result2 is False
        assert FailingClient.call_count == 3

    async with db_session.async_session_maker() as db:
        updated2 = await db.get(CallSession, sid)
        assert updated2.webhook_status == "FAILED"


@pytest.mark.asyncio
async def test_shutdown_with_pending_task_leaves_nothing_running():
    """Application shutdown cancels and cleanly awaits all pending background tasks."""
    async def slow_background_job():
        await asyncio.sleep(60)

    t = spawn(slow_background_job(), name="slow-job")
    assert t in _BACKGROUND_TASKS
    assert not t.done()

    await shutdown_background_tasks()

    assert len(_BACKGROUND_TASKS) == 0
    assert t.done()
    assert t.cancelled()
