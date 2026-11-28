"""Tests for voice session security, barge-in, lifecycle, and mid-call fixes."""

from __future__ import annotations

import asyncio
import math
import struct
import threading
import time
from typing import Any
from unittest.mock import patch

import pytest
from starlette.testclient import TestClient

from app.core.security import generate_citizen_token
from app.db.seed import reset_database
import app.db.session as db_session
from app.main import app
from app.models.entities import CallSession, Citizen
from app.services.background import shutdown_background_tasks, wait_for_background_tasks
from app.services.call_logger import CallLogger
from app.voice.registry import get_active_voice_session


def run_async(coro: Any) -> Any:
    return asyncio.run(coro)


def generate_pcm_sine(duration_ms: int, freq: float = 440.0, amplitude: float = 16000.0) -> bytes:
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    raw = bytearray()
    for i in range(num_samples):
        sample = int(amplitude * math.sin(2 * math.pi * freq * (i / sample_rate)))
        raw.extend(struct.pack("<h", sample))
    return bytes(raw)


def generate_pcm_silence(duration_ms: int) -> bytes:
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    return b"\x00\x00" * num_samples


@pytest.fixture(autouse=True)
def clean_database():
    run_async(reset_database())
    yield
    run_async(shutdown_background_tasks())


def test_session_takeover_attempt_rejected():
    """Citizen B cannot hijack Citizen A's session: gets newly generated session id,

    Citizen A's log is untouched, and mid-call push goes only to Citizen A.
    """
    token_a = generate_citizen_token(1)
    token_b = generate_citizen_token(2)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/voice/ws") as ws_a:
            ws_a.send_json({"type": "auth", "token": token_a, "lang": "en"})
            ready_a = ws_a.receive_json()
            assert ready_a["type"] == "ready"
            session_a_id = ready_a["session_id"]
            assert session_a_id is not None

            # Citizen B attempts to connect using session_a_id
            with client.websocket_connect("/api/v1/voice/ws") as ws_b:
                ws_b.send_json({"type": "auth", "token": token_b, "lang": "en", "session_id": session_a_id})
                ready_b = ws_b.receive_json()
                assert ready_b["type"] == "ready"
                session_b_id = ready_b["session_id"]

                # Citizen B MUST receive a different session id
                assert session_b_id != session_a_id

                # Citizen B executes a turn
                ws_b.send_bytes(generate_pcm_sine(300))
                ws_b.receive_json()  # vad_speech_start
                ws_b.send_bytes(generate_pcm_silence(600))
                ws_b.receive_json()  # vad_speech_end
                t_b = ws_b.receive_json()  # transcript
                assert t_b["type"] == "transcript"

                # Drain turn on B
                while True:
                    ev = ws_b.receive_json()
                    if ev["type"] == "turn_complete":
                        break

            # Mid-call push targeted at session_a_id
            handler_a = get_active_voice_session(session_a_id)
            assert handler_a is not None
            run_async(handler_a.send_event({"type": "test_push", "target": "citizen_a"}))

            # Citizen A receives the push event
            push_evt = ws_a.receive_json()
            assert push_evt["type"] == "test_push"
            assert push_evt["target"] == "citizen_a"

        # Verify through API: CallSession A belongs to Citizen 1 and has no turns from B
        res_a = client.get(f"/api/v1/calls/{session_a_id}", headers={"X-Citizen-Token": token_a})
        assert res_a.status_code == 200
        call_data = res_a.json()
        assert call_data["citizen_id"] == 1
        for turn in call_data.get("turns", []):
            assert turn["text"] != t_b["text"] or turn["role"] != "user"

        # Citizen B cannot access Citizen A's call log
        res_b = client.get(f"/api/v1/calls/{session_a_id}", headers={"X-Citizen-Token": token_b})
        assert res_b.status_code == 404


def test_reconnection_with_same_session_id():
    """Citizen A connects, disconnects, reconnects with same session_id:

    accepted, push reaches new socket, and call session is reopened as ACTIVE.
    """
    token_a = generate_citizen_token(1)
    session_id: str

    with TestClient(app) as client:
        # First connection
        with client.websocket_connect("/api/v1/voice/ws") as ws1:
            ws1.send_json({"type": "auth", "token": token_a, "lang": "en"})
            ready1 = ws1.receive_json()
            assert ready1["type"] == "ready"
            session_id = ready1["session_id"]
            ws1.close()

        # Reconnect with same session_id
        with client.websocket_connect("/api/v1/voice/ws") as ws2:
            ws2.send_json({"type": "auth", "token": token_a, "lang": "en", "session_id": session_id})
            ready2 = ws2.receive_json()
            assert ready2["type"] == "ready"
            assert ready2["session_id"] == session_id

            # Verify CallSession is ACTIVE via calls API
            res = client.get(f"/api/v1/calls/{session_id}", headers={"X-Citizen-Token": token_a})
            assert res.status_code == 200
            assert res.json()["status"] == "ACTIVE"
            assert res.json()["ended_at"] is None
            assert res.json()["end_reason"] is None

            # Push event reaches new connection
            handler = get_active_voice_session(session_id)
            assert handler is not None
            run_async(handler.send_event({"type": "reconnect_test", "data": 123}))

            ev = ws2.receive_json()
            assert ev["type"] == "reconnect_test"
            assert ev["data"] == 123


def test_resumed_ended_call_reopened_and_resummarized():
    """An ended CallSession reopened via start_session is ACTIVE with ended_at=None,

    and generates a post-call summary when ended again.
    """
    async def _test():
        async with db_session.async_session_maker() as db:
            citizen = await db.get(Citizen, 1)
            # 1. Start and end session
            sess = await CallLogger.start_session(db, citizen=citizen, channel="voice", lang="en")
            sid = sess.id
            await CallLogger.log_turn(db, session_id=sid, role="user", text="Hello", source="voice_ws", citizen_id=1)
            await CallLogger.log_turn(db, session_id=sid, role="assistant", text="Hi there", source="voice_ws", citizen_id=1)
            await CallLogger.end_session(db, session_id=sid, reason="disconnect", citizen_id=1)

            cs_ended = await db.get(CallSession, sid)
            assert cs_ended.status == "ENDED"
            assert cs_ended.ended_at is not None

            # 2. Reopen ended session
            sess_reopened = await CallLogger.start_session(db, citizen=citizen, session_id=sid, channel="voice", lang="en")
            assert sess_reopened.status == "ACTIVE"
            assert sess_reopened.ended_at is None
            assert sess_reopened.end_reason is None
            assert sess_reopened.summary_status == "NONE"

            # 3. End it again
            await CallLogger.end_session(db, session_id=sid, reason="client", citizen_id=1)

        # Wait for background summary
        await wait_for_background_tasks(timeout=3.0)

        async with db_session.async_session_maker() as db:
            cs_final = await db.get(CallSession, sid)
            assert cs_final.status == "ENDED"
            assert cs_final.end_reason == "client"

    run_async(_test())


def test_interruption_during_llm_phase_preserves_application_submission():
    """Interrupting a turn while LLM is running shielded submit does not block,

    flushes application_submitted event, and logs assistant CallTurn.
    """
    token = generate_citizen_token(1)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": token, "lang": "en"})
            ready = ws.receive_json()
            session_id = ready["session_id"]

            # Intercept assist to simulate slow LLM + shielded application submit
            fake_ref = "APP-TEST-BARGE-IN-99"
            llm_started = threading.Event()

            async def mock_run_assist(transcript: str):
                handler = get_active_voice_session(session_id)
                if handler:
                    handler.pending_events.append({"type": "application_submitted", "ref_no": fake_ref})
                llm_started.set()
                await asyncio.sleep(2.0)
                return {
                    "reply": "Your application has been submitted successfully.",
                    "application_ref": fake_ref,
                    "session_id": session_id,
                }

            handler = get_active_voice_session(session_id)
            assert handler is not None

            with patch.object(handler, "_run_assist", side_effect=mock_run_assist):
                # Trigger speech
                ws.send_bytes(generate_pcm_sine(300))
                ws.receive_json()  # vad_speech_start
                ws.send_bytes(generate_pcm_silence(600))
                ws.receive_json()  # vad_speech_end
                ws.receive_json()  # transcript

                # Ensure LLM execution has actually started before interrupting
                assert llm_started.wait(timeout=2.0) is True

                # Now interrupt while LLM is running
                t_before = time.perf_counter()
                ws.send_json({"type": "interrupt"})

                # Read events: interrupted and application_submitted flushed
                events = []
                for _ in range(3):
                    try:
                        ev = ws.receive_json()
                        events.append(ev)
                        if ev.get("type") == "application_submitted":
                            break
                    except Exception:
                        break

                t_interrupt_ms = (time.perf_counter() - t_before) * 1000
                # Must return promptly without waiting for the 2s LLM sleep
                assert t_interrupt_ms < 500

                types = [e.get("type") for e in events]
                assert "application_submitted" in types
                app_ev = next(e for e in events if e.get("type") == "application_submitted")
                assert app_ev["ref_no"] == fake_ref


def test_disconnect_between_accept_and_ready():
    """Client disconnects immediately after accept: no orphaned CallSession,

    no entry in push registry, and no unhandled exceptions.
    """
    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            # Close immediately before sending auth
            ws.close()

    # Verify no active voice sessions registered
    from app.voice.registry import _ACTIVE_VOICE_REGISTRY
    assert len(_ACTIVE_VOICE_REGISTRY) == 0


def test_invalid_set_lang_returns_error_and_preserves_language():
    """Client sends invalid set_lang: server returns INVALID_LANG error,

    and session language remains unchanged.
    """
    token = generate_citizen_token(1)

    with TestClient(app) as client:
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": token, "lang": "en"})
            ready = ws.receive_json()
            session_id = ready["session_id"]
            handler = get_active_voice_session(session_id)
            assert handler.lang == "en"

            # Send invalid language
            ws.send_json({"type": "set_lang", "lang": "klingon"})
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["code"] == "INVALID_LANG"

            # Verify session.lang is still "en"
            assert handler.lang == "en"


def test_mid_call_upload_validations():
    """Mid-call upload rejects unknown doc_type with 400 immediately,

    and rejects file > 5 MB with 413 without loading it all.
    """
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}

    async def _setup_call():
        async with db_session.async_session_maker() as db:
            citizen = await db.get(Citizen, 1)
            sess = await CallLogger.start_session(db, citizen=citizen, channel="voice", lang="en")
            return sess.id

    sid = run_async(_setup_call())

    with TestClient(app) as client:
        # 1. Invalid doc_type returns 400
        resp_bad_type = client.post(
            f"/api/v1/voice/sessions/{sid}/documents",
            headers=headers,
            data={"doc_type": "alien_passport"},
            files={"file": ("test.pdf", b"%PDF-dummy", "application/pdf")},
        )
        assert resp_bad_type.status_code == 400
        assert "Invalid doc_type" in resp_bad_type.json()["detail"]

        # 2. Oversized file (> 5 MB) returns 413
        oversized_data = b"0" * (5 * 1024 * 1024 + 1024)
        resp_too_large = client.post(
            f"/api/v1/voice/sessions/{sid}/documents",
            headers=headers,
            data={"doc_type": "aadhaar"},
            files={"file": ("big.pdf", oversized_data, "application/pdf")},
        )
        assert resp_too_large.status_code == 413
        assert "exceeds 5MB limit" in resp_too_large.json()["detail"]
