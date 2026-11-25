"""Tests for Real-time Voice WebSocket endpoint /api/v1/voice/ws."""

from __future__ import annotations

import asyncio
import math
import struct
import time
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
import app.db.session as db_session
from app.main import app
from app.models.entities import Application
from app.voice.vad import EnergyVAD, VADEventType


def generate_pcm_sine(duration_ms: int, freq: float = 440.0, amplitude: float = 16000.0) -> bytes:
    """Generate 16 kHz, 16-bit mono little-endian sine wave PCM."""
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    raw = bytearray()
    for i in range(num_samples):
        sample = int(amplitude * math.sin(2 * math.pi * freq * (i / sample_rate)))
        raw.extend(struct.pack("<h", sample))
    return bytes(raw)


def generate_pcm_silence(duration_ms: int) -> bytes:
    """Generate 16 kHz, 16-bit mono silence PCM."""
    sample_rate = 16000
    num_samples = int(sample_rate * (duration_ms / 1000.0))
    return b"\x00\x00" * num_samples


def test_vad_unit_logic():
    """Unit test EnergyVAD: speech start, silence detection, and noise rejection."""
    vad = EnergyVAD(energy_threshold=500.0, silence_ms=500, min_speech_ms=200)

    # 1. Noise burst: 100ms speech + 100ms silence (should be ignored)
    events = vad.process_pcm(generate_pcm_sine(100))
    assert len(events) == 0
    assert not vad.in_speech

    events = vad.process_pcm(generate_pcm_silence(100))
    assert len(events) == 0
    assert not vad.in_speech

    # 2. Genuine speech: 300ms speech (should trigger SPEECH_START)
    events = vad.process_pcm(generate_pcm_sine(300))
    assert any(e.event_type == VADEventType.SPEECH_START for e in events)
    assert vad.in_speech

    # 3. Trailing silence: 600ms silence (should trigger SPEECH_END)
    events = vad.process_pcm(generate_pcm_silence(600))
    assert any(e.event_type == VADEventType.SPEECH_END for e in events)
    assert not vad.in_speech


@pytest.mark.asyncio
async def test_ws_auth_failure_invalid_token():
    """Auth failure closes with 4401."""
    await seed_database()
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": "invalid_bogus_token"})
            msg = ws.receive_json()
            assert msg["type"] == "error"
            assert msg["code"] == "AUTH_FAILED"
            # Next read or context exit triggers close
            ws.receive_json()
    assert exc_info.value.code == 4401


@pytest.mark.asyncio
async def test_ws_token_in_query_rejected():
    """Token in the URL is not accepted and closes with 4401."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/api/v1/voice/ws?token={token}") as ws:
            msg = ws.receive_json()
            assert msg["type"] == "error"
            assert msg["code"] == "AUTH_FAILED"
            ws.receive_json()
    assert exc_info.value.code == 4401


@pytest.mark.asyncio
async def test_ws_auth_timeout():
    """Auth message must arrive within timeout or close with 4408."""
    await seed_database()
    client = TestClient(app)
    from unittest.mock import patch

    with patch("app.api.v1.voice_ws.get_settings") as mock_settings:
        cfg = get_settings().model_copy(update={"WS_AUTH_TIMEOUT_SECONDS": 0.05})
        mock_settings.return_value = cfg
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/api/v1/voice/ws") as ws:
                time.sleep(0.08)
                ws.receive_json()
        assert exc_info.value.code == 4408


@pytest.mark.asyncio
async def test_ws_full_mock_turn_event_order():
    """A full mock turn emits events in the right order:
    ready, vad_speech_start, vad_speech_end, transcript, assistant_text, audio_chunk, turn_complete.
    """
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        # 1. Auth
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ready = ws.receive_json()
        assert ready["type"] == "ready"
        assert ready["sample_rate"] == 16000

        # 2. Send 300ms speech PCM (triggers vad_speech_start)
        ws.send_bytes(generate_pcm_sine(300))
        ev_start = ws.receive_json()
        assert ev_start["type"] == "vad_speech_start"

        # 3. Send 600ms silence PCM (triggers vad_speech_end)
        ws.send_bytes(generate_pcm_silence(600))
        ev_end = ws.receive_json()
        assert ev_end["type"] == "vad_speech_end"

        # 4. Turn processing: transcript
        ev_transcript = ws.receive_json()
        assert ev_transcript["type"] == "transcript"
        assert ev_transcript["final"] is True
        assert len(ev_transcript["text"]) > 0

        # 5. Assistant text and audio chunks
        received_types = []
        for _ in range(20):  # Read until turn_complete
            msg = ws.receive_json()
            received_types.append(msg["type"])
            if msg["type"] == "turn_complete":
                assert "turn_id" in msg
                assert "latency_ms" in msg
                assert "stt" in msg["latency_ms"]
                assert "first_text" in msg["latency_ms"]
                assert "first_audio" in msg["latency_ms"]
                assert "total" in msg["latency_ms"]
                break

        assert "assistant_text" in received_types
        assert "audio_chunk" in received_types
        assert received_types[-1] == "turn_complete"


@pytest.mark.asyncio
async def test_ws_noise_burst_ignored():
    """Noise burst shorter than VAD_MIN_SPEECH_MS (200ms) is ignored."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ready = ws.receive_json()
        assert ready["type"] == "ready"

        # Send 100ms noise burst + 300ms silence
        ws.send_bytes(generate_pcm_sine(100))
        ws.send_bytes(generate_pcm_silence(300))

        # Send ping to verify socket is still in IDLE and hasn't started a turn
        ws.send_json({"type": "ping"})
        msg = ws.receive_json()
        assert msg["type"] == "pong"


@pytest.mark.asyncio
async def test_ws_barge_in_cancels_turn():
    """Barge-in cancels in-flight TTS and emits interrupted."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ws.receive_json()  # ready

        # Start speech
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end

        # Wait for transcript
        msg1 = ws.receive_json()
        assert msg1["type"] == "transcript"

        # Send interrupt message while TTS/streaming is starting
        ws.send_json({"type": "interrupt"})

        # Collect events until interrupted is received
        found_interrupted = False
        for _ in range(10):
            ev = ws.receive_json()
            if ev["type"] == "interrupted":
                found_interrupted = True
                break

        assert found_interrupted is True


@pytest.mark.asyncio
async def test_ws_cancelled_turn_leaves_no_half_written_applications():
    """A cancelled turn leaves no half-written application rows."""
    await seed_database()
    from sqlalchemy import select

    # Count applications before
    async with db_session.async_session_maker() as s:
        res = await s.execute(select(Application))
        initial_apps = len(res.scalars().all())

    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ws.receive_json()  # ready

        # Trigger speech
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end

        # Immediately interrupt before any application submission could finish
        ws.send_json({"type": "interrupt"})
        # Collect events until interrupted is received
        found_interrupted = False
        for _ in range(10):
            ev = ws.receive_json()
            if ev["type"] == "interrupted":
                found_interrupted = True
                break
        assert found_interrupted is True

    # Verify no dangling application rows were created
    async with db_session.async_session_maker() as s:
        res = await s.execute(select(Application))
        current_apps = len(res.scalars().all())
    assert current_apps == initial_apps


@pytest.mark.asyncio
async def test_ws_superseded_connection():
    """A second connection for the same citizen supersedes the first with 4409."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws1:
        ws1.send_json({"type": "auth", "token": token, "lang": "en"})
        ready1 = ws1.receive_json()
        assert ready1["type"] == "ready"

        # Second connection for citizen 1 supersedes ws1
        with client.websocket_connect("/api/v1/voice/ws") as ws2:
            ws2.send_json({"type": "auth", "token": token, "lang": "en"})
            ready2 = ws2.receive_json()
            assert ready2["type"] == "ready"

            # Check that ws1 received error SUPERSEDED and was closed with 4409
            err = ws1.receive_json()
            assert err["type"] == "error"
            assert err["code"] == "SUPERSEDED"
            with pytest.raises(WebSocketDisconnect) as exc_info:
                ws1.receive_json()
            assert exc_info.value.code == 4409


@pytest.mark.asyncio
async def test_ws_idle_timeout():
    """Idle timeout closes the connection."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    from unittest.mock import patch
    # Patch idle timeout to 0.05s for quick testing
    with patch("app.api.v1.voice_ws.get_settings") as mock_settings:
        cfg = get_settings().model_copy(update={"WS_IDLE_TIMEOUT_SECONDS": 0.05})
        mock_settings.return_value = cfg
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/api/v1/voice/ws") as ws:
                ws.send_json({"type": "auth", "token": token, "lang": "en"})
                ws.receive_json()  # ready
                # Do nothing, wait for idle timeout
                time.sleep(0.1)
                ws.receive_json()
        assert exc_info.value.code == 1000


@pytest.mark.asyncio
async def test_ws_oversized_frame_closes_1009():
    """Oversized frame (> 65536 bytes) closes with 1009."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/v1/voice/ws") as ws:
            ws.send_json({"type": "auth", "token": token, "lang": "en"})
            ws.receive_json()  # ready

            # Send 70,000 bytes frame (> 65536)
            ws.send_bytes(b"\x00" * 70000)
            ws.receive_json()
    assert exc_info.value.code == 1009


@pytest.mark.asyncio
async def test_ws_malformed_json_returns_error_event_without_closing():
    """Malformed JSON returns an error event without closing."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ws.receive_json()  # ready

        # Send invalid text
        ws.send_text("this is not { valid json")
        err = ws.receive_json()
        assert err["type"] == "error"
        assert err["code"] == "INVALID_MESSAGE"

        # Connection remains open; send ping
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["type"] == "pong"


@pytest.mark.asyncio
async def test_ws_set_lang_changes_language():
    """set_lang changes reply language."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ws.receive_json()  # ready

        # Change language to Hindi
        ws.send_json({"type": "set_lang", "lang": "hi"})

        # Send end_of_turn to trigger a mock turn with Hindi reply
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end
        ws.receive_json()  # transcript

        # Collect assistant_text chunks
        hindi_found = False
        for _ in range(15):
            ev = ws.receive_json()
            if ev["type"] == "assistant_text":
                # Check for Devanagari characters
                if any("\u0900" <= c <= "\u097f" for c in ev["text"]):
                    hindi_found = True
            if ev["type"] == "turn_complete":
                break

        assert hindi_found is True


@pytest.mark.asyncio
async def test_ws_three_turn_scripted_mock_flow_with_application_submission():
    """Test 3-turn rotating scripted mock STT workflow:
    1) 'What schemes are available for me?'
    2) 'apply for housing subsidy'
    3) 'yes' -> Application submitted event emitted!
    """
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ready = ws.receive_json()
        assert ready["type"] == "ready"

        # Turn 1: "What schemes are available for me?"
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end
        t1 = ws.receive_json()
        assert t1["type"] == "transcript"
        assert t1["text"] == "What schemes are available for me?"
        while True:
            ev = ws.receive_json()
            if ev["type"] == "turn_complete":
                break

        # Turn 2: "apply for housing subsidy"
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end
        t2 = ws.receive_json()
        assert t2["type"] == "transcript"
        assert t2["text"] == "apply for housing subsidy"
        while True:
            ev = ws.receive_json()
            if ev["type"] == "turn_complete":
                break

        # Turn 3: "yes" -> confirms and submits!
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end
        t3 = ws.receive_json()
        assert t3["type"] == "transcript"
        assert t3["text"] == "yes"

        events_t3 = []
        app_submitted = False
        ref_no = None
        while True:
            ev = ws.receive_json()
            events_t3.append(ev)
            if ev["type"] == "application_submitted":
                app_submitted = True
                ref_no = ev["ref_no"]
            if ev["type"] == "turn_complete":
                break

        assert app_submitted is True
        assert ref_no is not None
        assert ref_no.startswith("APP-")


@pytest.mark.asyncio
async def test_ws_abrupt_disconnect_cleans_up_all_tasks():
    """An abrupt disconnect in the middle of a turn leaves no pending session or turn tasks."""
    await seed_database()
    token = generate_citizen_token(1)
    client = TestClient(app)

    with client.websocket_connect("/api/v1/voice/ws") as ws:
        ws.send_json({"type": "auth", "token": token, "lang": "en"})
        ready = ws.receive_json()
        assert ready["type"] == "ready"

        # Start a turn
        ws.send_bytes(generate_pcm_sine(300))
        ws.receive_json()  # vad_speech_start
        ws.send_bytes(generate_pcm_silence(600))
        ws.receive_json()  # vad_speech_end

        # Read transcript and first text chunk so turn is actively executing in middle of streaming
        ws.receive_json()  # transcript
        chunk1 = ws.receive_json()  # assistant_text
        assert chunk1["type"] == "assistant_text"

        # Disconnect abruptly in the middle of turn without reading remaining chunks or turn_complete
        pass

    from app.voice.session import _ACTIVE_SESSIONS
    assert 1 not in _ACTIVE_SESSIONS

    tasks = [t for t in asyncio.all_tasks() if not t.done()]
    turn_tasks = [t for t in tasks if "_execute_turn" in getattr(t.get_coro(), "__qualname__", "")]
    assert len(turn_tasks) == 0




