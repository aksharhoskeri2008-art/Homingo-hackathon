"""Real-time voice WebSocket endpoint /api/v1/voice/ws."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Optional
from urllib.parse import urlparse
import uuid

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import verify_citizen_token
from app.core.site_access import COOKIE_NAME, is_valid_site_access_cookie
import app.db.session as db_session
from app.models.entities import AssistSession, CallSession, Citizen
from app.services.call_logger import CallLogger
from app.voice.languages import LANGUAGES
from app.voice.registry import get_active_voice_session, register_active_voice_session
from app.voice.session import (
    VoiceSession,
    register_session,
    unregister_session,
)
from app.voice.vad import VADEventType

logger = logging.getLogger(__name__)

def is_same_origin(
    origin: Optional[str],
    host_header: Optional[str],
    x_forwarded_host: Optional[str] = None,
    x_forwarded_proto: Optional[str] = None,
    trust_proxy: bool = False,
) -> bool:
    """Check if origin host:port matches the request Host header (same-origin).

    When trust_proxy is True, honours the first X-Forwarded-Host address and X-Forwarded-Proto.
    """
    if not origin:
        return False
    try:
        parsed = urlparse(origin)
        origin_netloc = parsed.netloc.lower()

        effective_host = ""
        if trust_proxy and x_forwarded_host:
            effective_host = x_forwarded_host.split(",")[0].strip().lower()
        elif host_header:
            effective_host = host_header.strip().lower()

        if not effective_host or origin_netloc != effective_host:
            return False

        if trust_proxy and x_forwarded_proto:
            expected_proto = x_forwarded_proto.split(",")[0].strip().lower()
            if parsed.scheme and parsed.scheme.lower() != expected_proto:
                return False

        return True
    except Exception:
        return False


router = APIRouter(prefix="/api/v1/voice", tags=["Voice Realtime"])


@router.websocket("/ws")
async def voice_websocket(websocket: WebSocket) -> None:
    """Real-time bidirectional voice assistant WebSocket endpoint."""
    settings = get_settings()

    # Rule -1: When SITE_ACCESS_CODE is set, require valid site_access cookie before accepting
    if settings.SITE_ACCESS_CODE and settings.SITE_ACCESS_CODE.strip():
        cookie = websocket.cookies.get(COOKIE_NAME)
        if not is_valid_site_access_cookie(cookie, settings):
            logger.warning("Voice WS: connection rejected: site_access cookie missing or invalid")
            await websocket.close(code=4401, reason="site access required")
            return

    # Rule 0: When DEMO_MODE is False, reject any Origin that is neither same-origin
    # (matching request's Host header or X-Forwarded-Host when trust_proxy=True) nor listed in WS_ALLOWED_ORIGINS with code 4403 before auth.
    origin = websocket.headers.get("origin")
    if not settings.DEMO_MODE:
        host = websocket.headers.get("host")
        xfh = websocket.headers.get("x-forwarded-host")
        xfp = websocket.headers.get("x-forwarded-proto")
        allowed_ws = settings.get_ws_allowed_origins()
        is_allowed = is_same_origin(
            origin=origin,
            host_header=host,
            x_forwarded_host=xfh,
            x_forwarded_proto=xfp,
            trust_proxy=settings.TRUST_PROXY,
        ) or (bool(origin) and origin in allowed_ws)
        if not is_allowed:
            logger.warning(
                "Voice WS: refused origin '%s' with Host '%s' (not same-origin and not in WS_ALLOWED_ORIGINS)",
                origin,
                host,
            )
            await websocket.close(code=4403)
            return

    await websocket.accept()

    # Rule 1: Never accept tokens in query string or URL
    if websocket.query_params.get("token"):
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "code": "AUTH_FAILED",
                    "message": "Token in query string is forbidden.",
                }
            )
        )
        await websocket.close(code=4401)
        return

    # Rule 2: First client message must be JSON auth within timeout
    try:
        raw_auth_msg = await asyncio.wait_for(
            websocket.receive(),
            timeout=float(getattr(settings, "WS_AUTH_TIMEOUT_SECONDS", 5.0)),
        )
    except asyncio.TimeoutError:
        logger.warning("Voice WS: auth timeout after 5s")
        await websocket.close(code=4408)
        return
    except Exception as exc:
        logger.warning("Voice WS: receive error on auth: %s", exc)
        await websocket.close(code=4401)
        return

    # Check for disconnect frame
    if raw_auth_msg.get("type") == "websocket.disconnect":
        return

    text_data = raw_auth_msg.get("text")
    if not text_data:
        await websocket.send_text(
            json.dumps({"type": "error", "code": "AUTH_FAILED", "message": "Expected JSON auth message."})
        )
        await websocket.close(code=4401)
        return

    try:
        auth_payload = json.loads(text_data)
    except Exception:
        await websocket.send_text(
            json.dumps({"type": "error", "code": "AUTH_FAILED", "message": "Malformed auth payload."})
        )
        await websocket.close(code=4401)
        return

    if auth_payload.get("type") != "auth" or not auth_payload.get("token"):
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "code": "AUTH_FAILED",
                    "message": "Invalid auth message structure.",
                }
            )
        )
        await websocket.close(code=4401)
        return

    # Verify citizen token
    token = auth_payload["token"]
    citizen_id = None
    try:
        citizen_id = verify_citizen_token(token)
    except HTTPException:
        citizen_id = None
    except Exception:
        citizen_id = None

    if not citizen_id:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "code": "AUTH_FAILED",
                    "message": "Citizen token verification failed or expired.",
                }
            )
        )
        await websocket.close(code=4401)
        return

    citizen = None
    async with db_session.async_session_maker() as db:
        res = await db.execute(select(Citizen).where(Citizen.id == citizen_id))
        citizen = res.scalar_one_or_none()

    if not citizen:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "error",
                    "code": "AUTH_FAILED",
                    "message": "Citizen not found.",
                }
            )
        )
        await websocket.close(code=4401)
        return

    # Validate session_id candidate or generate new UUID
    raw_sid = auth_payload.get("session_id")
    session_id: str
    validated = False
    if raw_sid:
        try:
            cand_uuid = str(uuid.UUID(str(raw_sid)))
            async with db_session.async_session_maker() as db_val:
                cs = await db_val.get(CallSession, cand_uuid)
                ass = await db_val.get(AssistSession, cand_uuid)
                if cs is not None and cs.citizen_id != citizen.id:
                    logger.warning(
                        "Voice WS: citizen %s attempted to use CallSession %s belonging to citizen %s",
                        citizen.id,
                        cand_uuid,
                        cs.citizen_id,
                    )
                elif ass is not None and ass.citizen_id != citizen.id:
                    logger.warning(
                        "Voice WS: citizen %s attempted to use AssistSession %s belonging to citizen %s",
                        citizen.id,
                        cand_uuid,
                        ass.citizen_id,
                    )
                else:
                    session_id = cand_uuid
                    validated = True
        except (ValueError, TypeError, AttributeError):
            logger.warning("Voice WS: invalid UUID session_id candidate '%s'", raw_sid)

    if not validated:
        session_id = str(uuid.uuid4())

    session: Optional[VoiceSession] = None
    try:
        # Initialize VoiceSession with validated session_id
        session = VoiceSession(
            websocket=websocket,
            citizen=citizen,
            session_id=session_id,
            lang=auth_payload.get("lang"),
            settings=settings,
        )

        # Enforce single active socket per citizen
        old_session = register_session(session)
        if old_session:
            logger.info("Superseding previous active session for citizen %s", citizen.id)
            await old_session.supersede()

        # Register in active voice push registry
        register_active_voice_session(session.session_id, session)

        # Start call logging session
        async with db_session.async_session_maker() as db_start:
            await CallLogger.start_session(
                db=db_start,
                citizen=citizen,
                channel="voice",
                lang=session.lang,
                session_id=session.session_id,
            )

        # Send ready event with the actual session_id used
        await session.send_json(
            {
                "type": "ready",
                "session_id": session.session_id,
                "lang": session.lang,
                "sample_rate": 16000,
            }
        )

        session_start_time = time.time()

        while True:
            # Check maximum session duration
            if time.time() - session_start_time > settings.WS_MAX_SESSION_SECONDS:
                logger.info("WS session reached max session limit of %ss", settings.WS_MAX_SESSION_SECONDS)
                await session.close(code=1000, reason="Max session duration exceeded.")
                break

            # Wait for next frame with idle timeout
            try:
                msg = await asyncio.wait_for(
                    websocket.receive(),
                    timeout=float(settings.WS_IDLE_TIMEOUT_SECONDS),
                )
            except asyncio.TimeoutError:
                logger.info("WS session idle timeout after %ss", settings.WS_IDLE_TIMEOUT_SECONDS)
                session.is_idle = True
                await session.close(code=1000, reason="Idle timeout.")
                break

            msg_type = msg.get("type")
            if msg_type == "websocket.disconnect":
                logger.info("WS client disconnected cleanly")
                break

            session.touch()

            # Handle binary PCM audio frame
            pcm_bytes = msg.get("bytes")
            if pcm_bytes is not None:
                if len(pcm_bytes) > settings.WS_MAX_FRAME_BYTES:
                    logger.warning("WS frame exceeded %s bytes, closing with 1009", settings.WS_MAX_FRAME_BYTES)
                    await session.close(code=1009, reason="Frame size exceeded limit.")
                    break

                events = session.vad.process_pcm(pcm_bytes)
                for event in events:
                    if event.event_type == VADEventType.SPEECH_START:
                        await session.send_json({"type": "vad_speech_start"})
                        await session.handle_interrupt(reason="vad_speech_start")
                    elif event.event_type == VADEventType.SPEECH_END:
                        await session.send_json({"type": "vad_speech_end"})
                        if event.audio_pcm:
                            await session.trigger_turn(event.audio_pcm)
                continue

            # Handle text control frame
            text_str = msg.get("text")
            if text_str is not None:
                if len(text_str.encode("utf-8")) > settings.WS_MAX_FRAME_BYTES:
                    logger.warning("WS text frame exceeded %s bytes, closing with 1009", settings.WS_MAX_FRAME_BYTES)
                    await session.close(code=1009, reason="Frame size exceeded limit.")
                    break

                try:
                    payload = json.loads(text_str)
                except Exception:
                    # Return error event without closing
                    await session.send_json(
                        {
                            "type": "error",
                            "code": "INVALID_MESSAGE",
                            "message": "Malformed JSON message.",
                        }
                    )
                    continue

                req_type = payload.get("type")
                if req_type == "ping":
                    await session.send_json({"type": "pong"})
                elif req_type == "interrupt":
                    await session.handle_interrupt(reason="user_interrupt")
                elif req_type == "end_of_turn":
                    pcm = session.vad.force_end_of_speech()
                    if pcm:
                        await session.send_json({"type": "vad_speech_end"})
                        await session.trigger_turn(pcm)
                elif req_type == "set_lang":
                    new_lang = payload.get("lang")
                    clean_code = str(new_lang).strip().lower().split("-")[0].split("_")[0] if new_lang else ""
                    if not clean_code or clean_code not in LANGUAGES:
                        await session.send_json(
                            {
                                "type": "error",
                                "code": "INVALID_LANG",
                                "message": f"Unsupported language '{new_lang}'.",
                            }
                        )
                    else:
                        session.lang = clean_code
                else:
                    await session.send_json(
                        {
                            "type": "error",
                            "code": "INVALID_MESSAGE",
                            "message": f"Unknown message type '{req_type}'.",
                        }
                    )

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as exc:
        logger.exception("Unexpected exception in voice WebSocket session: %s", exc)
        if session is not None:
            try:
                await session.send_json(
                    {
                        "type": "error",
                        "code": "INTERNAL",
                        "message": "An internal error occurred.",
                    }
                )
                await session.close(code=1011)
            except Exception:
                pass
    finally:
        if session is not None:
            # 1. Unregister active session
            try:
                unregister_session(session)
            except Exception as exc:
                logger.warning("Voice WS: error during unregister_session: %s", exc)

            # 2. Session cleanup
            try:
                await session.cleanup()
                logger.info("Voice WS session terminated for citizen %s", citizen.id)
            except Exception as exc:
                logger.warning("Voice WS: error during session.cleanup: %s", exc)

            # 3. End call session in CallLogger if no other live VoiceSession is registered
            try:
                active_ws = get_active_voice_session(session.session_id)
                if active_ws is None or active_ws is session:
                    end_reason = "disconnect"
                    if getattr(session, "is_superseded", False):
                        end_reason = "superseded"
                    elif getattr(session, "is_idle", False):
                        end_reason = "idle"
                    async with db_session.async_session_maker() as db_end:
                        await CallLogger.end_session(
                            db_end,
                            session_id=session.session_id,
                            reason=end_reason,
                            citizen_id=citizen.id,
                        )
                else:
                    logger.info("Voice WS: skipping end_session for %s because another live session is registered", session.session_id)
            except Exception as exc:
                logger.warning("Voice WS: error during CallLogger.end_session: %s", exc)
