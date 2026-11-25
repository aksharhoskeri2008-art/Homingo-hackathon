"""Voice session manager for real-time WebSocket communication."""

from __future__ import annotations

import asyncio
from collections import deque
import contextlib
import io
import json
import logging
import time
from typing import Any, Optional
import uuid
import wave

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from app.core.config import Settings, get_settings
import app.db.session as db_session
from app.models.entities import Citizen
from app.services.assist_service import AssistService
from app.services.call_logger import CallLogger
from app.services.i18n import t
from app.voice.languages import get_language_info
from app.voice.providers import (
    MockTTS,
    STTProvider,
    ScriptedMockSTT,
    TTSProvider,
    VoiceError,
    get_stt_provider,
    get_tts_provider,
)
from app.voice.registry import register_active_voice_session, unregister_active_voice_session
from app.voice.vad import EnergyVAD, VADProvider
from app.voice.voice_service import split_into_sentences

logger = logging.getLogger(__name__)


def pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Convert raw 16-bit mono PCM bytes to standard WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class VoiceSession:
    """Manages an active real-time voice WebSocket session for a single citizen."""

    def __init__(
        self,
        websocket: WebSocket,
        citizen: Citizen,
        session_id: Optional[str] = None,
        lang: Optional[str] = None,
        settings: Optional[Settings] = None,
        stt_provider: Optional[STTProvider] = None,
        tts_provider: Optional[TTSProvider] = None,
        vad_provider: Optional[VADProvider] = None,
    ) -> None:
        self.websocket = websocket
        self.citizen = citizen
        self.session_id = session_id or str(uuid.uuid4())
        self.settings = settings or get_settings()

        # Language resolution with fallback
        lang_info = get_language_info(lang or citizen.preferred_lang or "en")
        self.lang = lang_info.code

        # VAD & Providers
        self.vad = vad_provider or EnergyVAD(settings=self.settings)

        if stt_provider is not None:
            self.stt_provider = stt_provider
        elif self.settings.MOCK_VOICE:
            self.stt_provider = ScriptedMockSTT()
        else:
            self.stt_provider = get_stt_provider(self.settings)

        self.tts_provider = tts_provider or (
            MockTTS() if self.settings.MOCK_VOICE else get_tts_provider(self.settings)
        )

        self.assist_service = AssistService()

        # Turn & Rate Limiting
        self.turn_times: deque[float] = deque()
        self.current_turn_task: Optional[asyncio.Task] = None
        self.current_phase: str = "idle"  # "idle", "stt", "llm", "tts"
        self.is_closed: bool = False
        self.is_superseded: bool = False
        self.is_idle: bool = False
        self.created_at: float = time.time()
        self.last_activity: float = time.time()

        # Register in active voice session registry for mid-call push events
        register_active_voice_session(self.session_id, self)

    def touch(self) -> None:
        """Update last activity timestamp."""
        self.last_activity = time.time()

    async def send_json(self, data: dict[str, Any]) -> None:
        """Send a JSON text message to the WebSocket client."""
        if self.is_closed or getattr(self.websocket, "client_state", None) != WebSocketState.CONNECTED:
            return
        try:
            await self.websocket.send_text(json.dumps(data))
        except Exception as exc:
            logger.debug("Failed to send WebSocket text frame: %s", exc)

    async def send_event(self, event: dict[str, Any]) -> None:
        """Push an arbitrary JSON event to the WebSocket client."""
        await self.send_json(event)

    async def push_voice_message(self, text: str) -> None:
        """Synthesize and stream TTS assistant_text and audio_chunk events to the client."""
        sentences = split_into_sentences(text)
        if not sentences and text:
            sentences = [text]
        for idx, sentence in enumerate(sentences):
            audio_b64 = ""
            try:
                audio_b64 = await self.tts_provider.synthesize(sentence, self.lang)
            except Exception as exc:
                logger.warning("TTS push message synthesis failed: %s", exc)

            await self.send_json(
                {
                    "type": "assistant_text",
                    "text": sentence,
                    "sentence_index": idx,
                }
            )
            if audio_b64:
                await self.send_json(
                    {
                        "type": "audio_chunk",
                        "base64": audio_b64,
                        "sentence_index": idx,
                        "format": "audio/wav",
                    }
                )

    def check_turn_rate_limit(self) -> bool:
        """Enforce maximum of 20 turns per minute per citizen."""
        now = time.time()
        while self.turn_times and now - self.turn_times[0] > 60:
            self.turn_times.popleft()
        if len(self.turn_times) >= 20:
            return False
        self.turn_times.append(now)
        return True

    async def handle_interrupt(self, reason: str = "user_interrupt") -> None:
        """Cancel active turn on speech start or explicit interrupt."""
        if self.current_turn_task and not self.current_turn_task.done():
            phase = self.current_phase
            logger.info("Interrupting turn in phase '%s' (reason: %s)", phase, reason)
            task = self.current_turn_task
            self.current_turn_task = None
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

            if phase == "tts" or reason == "user_interrupt":
                await self.send_json({"type": "interrupted"})

        self.current_phase = "idle"

    async def trigger_turn(self, pcm_bytes: bytes) -> None:
        """Start a new turn in background as an asyncio.Task owned by the session."""
        if self.is_closed or not pcm_bytes:
            return

        # Cancel any previous turn if still running
        if self.current_turn_task and not self.current_turn_task.done():
            await self.handle_interrupt(reason="new_speech")

        self.current_turn_task = asyncio.create_task(self._execute_turn(pcm_bytes))

    async def _run_assist(self, transcript: str) -> Optional[dict[str, Any]]:
        """Run assist service turn inside an isolated DB session context."""
        async with db_session.async_session_maker() as db_turn:
            return await self.assist_service.process_turn(
                db=db_turn,
                citizen=self.citizen,
                message=transcript,
                lang=self.lang,
                session_id=self.session_id,
            )

    async def _execute_turn(self, pcm_bytes: bytes) -> None:
        """Execute full turn: STT -> assist_service -> sentence TTS streaming -> turn_complete."""
        if not self.check_turn_rate_limit():
            await self.send_json(
                {
                    "type": "error",
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": "Rate limit exceeded (max 20 turns per minute).",
                }
            )
            return

        turn_id = str(uuid.uuid4())
        t_start = time.perf_counter()
        stt_ms = 0.0
        first_text_ms = 0.0
        first_audio_ms = 0.0

        wav_bytes = pcm_to_wav_bytes(pcm_bytes, 16000)

        # Phase 1: STT
        self.current_phase = "stt"
        t_stt0 = time.perf_counter()
        transcript = ""
        stt_failed = False

        try:
            transcript = await self.stt_provider.transcribe(
                wav_bytes, filename="audio.wav", lang=self.lang
            )
            stt_ms = (time.perf_counter() - t_stt0) * 1000
        except VoiceError as ve:
            logger.warning("Voice STT error: %s", ve)
            stt_failed = True
        except Exception as exc:
            logger.exception("Unexpected error in STT: %s", exc)
            stt_failed = True

        if stt_failed or not transcript or not transcript.strip():
            await self.send_json(
                {
                    "type": "error",
                    "code": "STT_FAILED",
                    "message": "Speech to text transcription failed.",
                }
            )
            # Send spoken friendly prompt from catalog
            fallback_text = t("voice.stt_error_reply", self.lang)
            self.current_phase = "tts"
            try:
                err_audio = await self.tts_provider.synthesize(fallback_text, self.lang)
            except Exception:
                err_audio = ""

            await self.send_json(
                {
                    "type": "assistant_text",
                    "text": fallback_text,
                    "sentence_index": 0,
                }
            )
            if err_audio:
                await self.send_json(
                    {
                        "type": "audio_chunk",
                        "base64": err_audio,
                        "sentence_index": 0,
                        "format": "audio/wav",
                    }
                )
            self.current_phase = "idle"
            return

        # Emit transcript event
        await self.send_json({"type": "transcript", "text": transcript, "final": True})

        # Audit log user turn
        async with db_session.async_session_maker() as db_log:
            await CallLogger.log_turn(
                db=db_log,
                session_id=self.session_id,
                role="user",
                text=transcript,
                source="voice_ws",
            )

        # Phase 2: LLM / Assist Service
        self.current_phase = "llm"
        assist_res: Optional[dict[str, Any]] = None

        assist_task = asyncio.create_task(self._run_assist(transcript))
        try:
            assist_res = await asyncio.shield(assist_task)
        except asyncio.CancelledError:
            with contextlib.suppress(BaseException):
                await assist_task
            self.current_phase = "idle"
            raise
        except Exception as exc:
            logger.exception("Assist process turn error: %s", exc)
            await self.send_json(
                {
                    "type": "error",
                    "code": "INTERNAL",
                    "message": "Assistant processing failed.",
                }
            )
            self.current_phase = "idle"
            return

        if not assist_res:
            self.current_phase = "idle"
            return

        # Update session ID if returned
        if assist_res.get("session_id"):
            self.session_id = assist_res["session_id"]

        # Check if an application was submitted
        if assist_res.get("application_ref"):
            await self.send_json(
                {
                    "type": "application_submitted",
                    "ref_no": assist_res["application_ref"],
                }
            )

        # Phase 3: TTS & Streaming
        self.current_phase = "tts"
        reply_text = assist_res.get("reply", "").strip()
        sentences = split_into_sentences(reply_text)
        if not sentences and reply_text:
            sentences = [reply_text]

        for idx, sentence in enumerate(sentences):
            if idx == 0:
                first_text_ms = (time.perf_counter() - t_start) * 1000

            # Synthesize sentence
            audio_b64 = ""
            try:
                audio_b64 = await self.tts_provider.synthesize(sentence, self.lang)
            except Exception as exc:
                logger.warning("TTS sentence synthesis failed: %s", exc)

            if idx == 0 and audio_b64:
                first_audio_ms = (time.perf_counter() - t_start) * 1000

            await self.send_json(
                {
                    "type": "assistant_text",
                    "text": sentence,
                    "sentence_index": idx,
                }
            )
            if audio_b64:
                await self.send_json(
                    {
                        "type": "audio_chunk",
                        "base64": audio_b64,
                        "sentence_index": idx,
                        "format": "audio/wav",
                    }
                )

        total_ms = (time.perf_counter() - t_start) * 1000
        latency_dict = {
            "stt": round(stt_ms, 2),
            "first_text": round(first_text_ms, 2),
            "first_audio": round(first_audio_ms, 2),
            "total": round(total_ms, 2),
        }
        await self.send_json(
            {
                "type": "turn_complete",
                "turn_id": turn_id,
                "latency_ms": latency_dict,
            }
        )
        self.current_phase = "idle"
        logger.info(
            "Turn %s completed in %.2f ms (stt=%.2f, first_text=%.2f, first_audio=%.2f)",
            turn_id,
            total_ms,
            stt_ms,
            first_text_ms,
            first_audio_ms,
        )

        # Audit log assistant turn
        async with db_session.async_session_maker() as db_log:
            await CallLogger.log_turn(
                db=db_log,
                session_id=self.session_id,
                role="assistant",
                text=reply_text,
                source="voice_ws",
                tool_calls=assist_res.get("tool_calls", []),
                application_ref=assist_res.get("application_ref"),
                latency_ms=latency_dict,
            )

    async def cleanup(self) -> None:
        """Clean up all tasks and resources owned by the session."""
        self.is_closed = True
        unregister_active_voice_session(self.session_id)
        if self.current_turn_task and not self.current_turn_task.done():
            self.current_turn_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.current_turn_task
        self.current_turn_task = None

    async def supersede(self) -> None:
        """Supersede this session when the same citizen connects from a new socket."""
        self.is_superseded = True
        try:
            await self.send_json(
                {
                    "type": "error",
                    "code": "SUPERSEDED",
                    "message": "Connection superseded by a newer session.",
                }
            )
        except Exception:
            pass
        await self.cleanup()
        try:
            await self.websocket.close(code=4409)
        except Exception:
            pass

    async def close(self, code: int = 1000, reason: str = "") -> None:
        """Cleanly close the session."""
        if self.is_closed:
            return
        await self.cleanup()
        try:
            await self.websocket.close(code=code, reason=reason)
        except Exception:
            pass


# Active connections registry: citizen_id -> VoiceSession
_ACTIVE_SESSIONS: dict[int, VoiceSession] = {}


def register_session(session: VoiceSession) -> Optional[VoiceSession]:
    """Register active voice session, returning any superseded previous session."""
    citizen_id = session.citizen.id
    old = _ACTIVE_SESSIONS.get(citizen_id)
    _ACTIVE_SESSIONS[citizen_id] = session
    return old


def unregister_session(session: VoiceSession) -> None:
    """Unregister active voice session."""
    citizen_id = session.citizen.id
    if _ACTIVE_SESSIONS.get(citizen_id) is session:
        del _ACTIVE_SESSIONS[citizen_id]
