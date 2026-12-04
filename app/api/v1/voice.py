from datetime import datetime, timezone
import logging
import time
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.guardrails import sanitize_input_text
from app.core.cost_guard import cost_guard
from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Application, CallSession, Citizen
from app.schemas.assist import VoiceTurnResponse
from app.schemas.error import make_error_responses
from app.schemas.vault_fields import CANONICAL_DOC_SCHEMAS
from app.schemas.voice import MidCallDocUploadResponse, VoiceConverseRequest, VoiceConverseResponse
from app.services.assist_service import AssistService, append_turn_and_cap_history, get_or_create_session
from app.services.call_logger import CallLogger
from app.services.i18n import t
from app.services.rule_engine import evaluate_eligibility, load_rules
from app.services.vault_service import get_citizen_vault, verify_and_store_document
from app.services.voice_converse_service import converse_audio, converse_text
from app.voice.providers import VoiceError
from app.voice.registry import get_active_voice_session
from app.voice.voice_service import VoiceService

router = APIRouter(prefix="/api/v1/voice", tags=["voice"])
logger = logging.getLogger(__name__)
voice_service = VoiceService()
assist_service = AssistService()

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB limit
CHUNK_SIZE = 64 * 1024  # 64 KB chunk

ALLOWED_AUDIO_MIMES = {
    "audio/wav", "audio/x-wav", "audio/wave",
    "audio/mp3", "audio/mpeg", "audio/x-mp3", "audio/x-mpeg-3",
    "audio/ogg", "application/ogg", "audio/opus",
    "audio/webm", "video/webm",
    "audio/m4a", "audio/mp4", "audio/x-m4a", "video/mp4",
}

from app.voice.rate_limit import _CITIZEN_VOICE_TURNS, check_and_record_voice_turn, get_citizen_voice_turns

_citizen_voice_turns = _CITIZEN_VOICE_TURNS


def check_voice_rate_limit(citizen_id: int) -> None:
    """Enforce maximum 20 voice turns per minute per citizen."""
    if not check_and_record_voice_turn(citizen_id, max_turns=20, window_seconds=60.0):
        now = time.time()
        recent = get_citizen_voice_turns(citizen_id, window_seconds=60.0)
        oldest = recent[0] if recent else now
        retry_after = max(1, int(60.0 - (now - oldest)))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Voice turn rate limit exceeded: maximum 20 turns per minute allowed.",
            headers={"Retry-After": str(retry_after)},
        )


def validate_audio_format(content_type: Optional[str], data: bytes) -> None:
    """Validate declared content-type and binary magic bytes for supported audio types."""
    if not content_type:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Audio upload must declare a supported Content-Type header.",
        )

    clean_mime = content_type.lower().split(";")[0].strip()
    if clean_mime not in ALLOWED_AUDIO_MIMES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported audio type '{clean_mime}'. Allowed: wav, mp3, ogg, webm, m4a.",
        )

    # Magic-bytes verification:
    # 1. WAV: RIFF....WAVE
    is_valid = False
    if "wav" in clean_mime:
        is_valid = len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    # 2. OGG: OggS
    elif "ogg" in clean_mime or "opus" in clean_mime:
        is_valid = len(data) >= 4 and data[:4] == b"OggS"
    # 3. MP3: ID3 or 0xFF 0xFB/0xF3/0xF2
    elif "mp3" in clean_mime or "mpeg" in clean_mime:
        is_id3 = len(data) >= 3 and data[:3] == b"ID3"
        is_sync = len(data) >= 2 and data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
        is_valid = is_id3 or is_sync
    # 4. WEBM: 1A45DFA3
    elif "webm" in clean_mime:
        is_valid = len(data) >= 4 and data[:4] == b"\x1a\x45\xdf\xa3"
    # 5. M4A / MP4: 'ftyp' at byte 4
    elif "m4a" in clean_mime or "mp4" in clean_mime:
        is_valid = len(data) >= 8 and data[4:8] == b"ftyp"

    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Audio binary magic bytes do not match declared content type '{clean_mime}'.",
        )


@router.post(
    "/turn",
    response_model=VoiceTurnResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit an audio turn for speech-to-text, LLM assistant, and text-to-speech",
    tags=["voice"],
    dependencies=[Depends(rate_limit("voice_turn", 20, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 413, 415, 422, 429, 503),
)
async def voice_turn(
    file: UploadFile = File(..., description="Audio file input from citizen microphone"),
    citizen_id: int = Form(..., description="Citizen ID"),
    lang: Optional[str] = Form(None, description="Preferred language code"),
    session_id: Optional[str] = Form(None, description="Session ID"),
    mock_transcript: Optional[str] = Form(None, description="Optional transcript override for demo/test"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> VoiceTurnResponse:
    """End-to-end voice turn: Sarvam STT -> /assist function calling -> Sarvam TTS."""
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Voice turn must be executed by authenticated citizen",
        )

    # 1. Rate limiting (20 turns per minute per citizen)
    check_voice_rate_limit(citizen_id)

    # 2. Chunked read with 10 MB limit (HTTP 413)
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Uploaded audio file exceeds the maximum allowed limit of 10 MB.",
            )
        chunks.append(chunk)

    audio_bytes = b"".join(chunks)
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file cannot be empty",
        )

    # 3. Audio format and magic-bytes check (HTTP 415)
    validate_audio_format(file.content_type, audio_bytes)

    effective_lang = lang or current_citizen.preferred_lang or "en"

    if not cost_guard.can_call_voice():
        logger.info(
            "CostGuard: VOICE_DAILY_TURN_LIMIT reached (%d turns today)",
            cost_guard.get_stats()["voice_turns_today"],
        )
        busy_reply = t("voice.busy", effective_lang)
        return VoiceTurnResponse(
            transcript="",
            reply_text=busy_reply,
            audio_base64="",
            audio_chunks=[],
            audio_format="wav",
            suggested_actions=[],
            application_ref=None,
            session_id=session_id or str(uuid.uuid4()),
            error_code="VOICE_LIMIT_REACHED",
        )

    # 4. Speech to text
    cost_guard.record_voice_turn()
    effective_mock_transcript = mock_transcript if voice_service.settings.MOCK_VOICE else None
    try:
        transcript = await voice_service.speech_to_text(
            audio_bytes=audio_bytes,
            filename=file.filename or "audio.wav",
            lang=effective_lang,
            mock_transcript=effective_mock_transcript,
        )
        transcript = sanitize_input_text(transcript)
    except VoiceError as ve:
        if ve.code == "STT_FAILED":
            # Requirement 1: Return 200 with error_code STT_FAILED, localized message, empty transcript
            fallback_reply = t("voice.stt_failed", effective_lang)
            return VoiceTurnResponse(
                transcript="",
                reply_text=fallback_reply,
                audio_base64="",
                suggested_actions=[],
                application_ref=None,
                session_id=session_id or str(uuid.uuid4()),
                audio_format="wav",
                error_code="STT_FAILED",
            )
        raise

    # 5. Process turn in AssistService
    assist_res = await assist_service.process_turn(
        db=db,
        citizen=current_citizen,
        message=transcript,
        lang=effective_lang,
        session_id=session_id,
    )

    # 6. Text to speech with sentence splitting and WAV concatenation
    audio_base64, audio_chunks, audio_fmt, tts_err = await voice_service.text_to_speech(
        text=assist_res["reply"],
        lang=effective_lang,
    )

    sid = assist_res["session_id"]
    await CallLogger.start_session(db, citizen=current_citizen, channel="voice", lang=effective_lang, session_id=sid)
    await CallLogger.log_turn(db, session_id=sid, role="user", text=transcript, source="voice_http")
    await CallLogger.log_turn(
        db,
        session_id=sid,
        role="assistant",
        text=assist_res["reply"],
        source="voice_http",
        tool_calls=assist_res.get("tool_calls", []),
        application_ref=assist_res.get("application_ref"),
    )

    return VoiceTurnResponse(
        transcript=transcript,
        reply_text=assist_res["reply"],
        audio_base64=audio_base64,
        audio_chunks=audio_chunks,
        audio_format=audio_fmt,
        suggested_actions=assist_res.get("suggested_actions", []),
        application_ref=assist_res.get("application_ref"),
        session_id=assist_res["session_id"],
        tts_error=tts_err,
    )


@router.post(
    "/sessions/{session_id}/documents",
    response_model=MidCallDocUploadResponse,
    summary="Upload and verify a document during an active voice session",
    tags=["voice"],
    dependencies=[Depends(rate_limit("voice_turn", 20, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 409, 413, 422, 429),
)
async def upload_session_document(
    session_id: str,
    doc_type: str = Form(..., description="Document type to verify and store"),
    file: UploadFile = File(..., description="Document file to upload"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Mid-call document upload, verification, eligibility check, and voice push."""
    # 1. Verify session exists, belongs to citizen, and is ACTIVE
    call_stmt = select(CallSession).where(CallSession.id == session_id)
    call_res = await db.execute(call_stmt)
    call_session = call_res.scalar_one_or_none()

    if not call_session or call_session.citizen_id != current_citizen.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call session not found",
        )

    if call_session.status == "ENDED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Call session has already ended",
        )

    # Validate doc_type BEFORE reading file
    if doc_type not in CANONICAL_DOC_SCHEMAS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid doc_type '{doc_type}'. Allowed types: {sorted(list(CANONICAL_DOC_SCHEMAS.keys()))}",
        )

    # 2. Verify and store document (read in chunks with hard 5MB limit)
    MAX_UPLOAD_SIZE = 5 * 1024 * 1024  # 5 MB
    chunks = []
    total_bytes = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size exceeds 5MB limit",
            )
        chunks.append(chunk)
    file_bytes = b"".join(chunks)

    mime_type = file.content_type or "application/octet-stream"

    try:
        doc = await verify_and_store_document(
            db=db,
            citizen_id=current_citizen.id,
            doc_type=doc_type,
            file_bytes=file_bytes,
            mime_type=mime_type,
            filename=file.filename,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve)) from ve

    # 3. Re-check last discussed scheme and MISSING_DOCS applications
    assist_session = await get_or_create_session(db, current_citizen.id, session_id)
    target_code = assist_session.last_scheme_code

    if not target_code:
        # Check citizen's applications with MISSING_DOCS
        app_stmt = (
            select(Application)
            .where(
                Application.citizen_id == current_citizen.id,
                Application.status == "MISSING_DOCS",
            )
            .order_by(Application.created_at.desc())
        )
        app_res = await db.execute(app_stmt)
        missing_app = app_res.scalars().first()
        if missing_app:
            target_code = missing_app.scheme_code

    all_schemes = load_rules()
    scheme_def = next((s for s in all_schemes if s.get("code") == target_code), None) if target_code else None
    scheme_name = scheme_def.get("name", target_code) if scheme_def else (target_code or "")

    # Re-evaluate eligibility for the scheme against updated vault
    vault = await get_citizen_vault(db, current_citizen.id)
    vault_profile = vault.get("verified_profile", {})
    verified_docs = vault.get("documents", [])
    verified_types = {d["doc_type"] for d in verified_docs if d.get("status") == "VERIFIED"}

    eval_result: dict = {}
    is_eligible = False
    missing_docs: list[str] = []

    if target_code:
        eval_result = evaluate_eligibility(
            scheme_code=target_code,
            vault_profile=vault_profile,
            verified_doc_types=list(verified_types),
            vault_documents=verified_docs,
            profile_sources=vault.get("profile_sources"),
        )
        is_eligible = eval_result.get("status") == "AUTO_APPROVED"
        missing_docs = eval_result.get("missing_docs", [])

    # 4. Build spoken-friendly assistant message
    lang = call_session.lang or current_citizen.preferred_lang or "en"
    doc_name = doc_type.replace("_", " ").title()
    now_iso = datetime.now(timezone.utc).isoformat()

    if doc.status in ("NEEDS_REVIEW", "PENDING"):
        msg = t("voice.doc_needs_review", lang, doc_name=doc_name)
    elif doc.status == "VERIFIED":
        if target_code and is_eligible and not missing_docs:
            msg = t("voice.doc_verified_eligible", lang, doc_name=doc_name, scheme_name=scheme_name)
            # Only when VERIFIED and no required docs are missing, set pending_confirmation in full shape
            domain = scheme_def.get("domain") if scheme_def else None
            assist_session.pending_confirmation = {
                "scheme_code": target_code,
                "domain": domain,
                "pending_id": str(uuid.uuid4()),
                "pending_set_at": now_iso,
                "turns_at_set": len(assist_session.history or []),
                "ambiguous_count": 0,
                "form_data": {},
            }
            assist_session.last_scheme_code = target_code
        elif target_code and missing_docs:
            msg = t("voice.doc_verified_missing", lang, doc_name=doc_name, missing_docs=", ".join(missing_docs))
        else:
            msg = t("voice.doc_verified_general", lang, doc_name=doc_name)
    else:
        msg = f"Your {doc_name} was processed with status {doc.status}."

    # Update assist session history with the uploaded document note as assistant turn
    append_turn_and_cap_history(assist_session, "assistant", msg)
    flag_modified(assist_session, "history")
    flag_modified(assist_session, "pending_confirmation")
    await db.commit()

    # 5. Log the message as an assistant turn with source "system_event"
    await CallLogger.log_turn(
        db=db,
        session_id=session_id,
        role="assistant",
        text=msg,
        source="system_event",
        citizen_id=current_citizen.id,
    )

    # 6. Push to active WebSocket if exists
    voice_handler = get_active_voice_session(session_id)
    pushed_to_voice = False
    if voice_handler:
        try:
            await voice_handler.send_event(
                {
                    "type": "document_verified",
                    "doc_type": doc_type,
                    "status": doc.status,
                    "scheme_code": target_code,
                }
            )
            await voice_handler.push_voice_message(msg)
            pushed_to_voice = True
        except Exception:
            pass

    return {
        "verification_result": {
            "id": doc.id,
            "doc_type": doc.doc_type,
            "status": doc.status,
            "confidence": doc.confidence,
            "warnings": doc.warnings,
        },
        "eligibility_snapshot": {
            "scheme_code": target_code,
            "scheme_name": scheme_name,
            "status": eval_result.get("status"),
            "is_eligible": is_eligible,
            "missing_docs": missing_docs,
        },
        "message": msg,
        "pushed_to_voice": pushed_to_voice,
    }


@router.post(
    "/converse",
    response_model=VoiceConverseResponse,
    status_code=status.HTTP_200_OK,
    summary="Process voice or text transcript with DB-grounded intent and UI actions",
    tags=["voice"],
    dependencies=[Depends(rate_limit("voice_converse", 30, 60, "ip"))],
    responses=make_error_responses(422, 429),
)
async def voice_converse(
    payload: VoiceConverseRequest,
    db: AsyncSession = Depends(get_db),
) -> VoiceConverseResponse:
    """Conversational endpoint for JanaSeva Voice Assistant (works for guests and citizens)."""
    return await converse_text(
        db=db,
        transcript=payload.transcript,
        language=payload.language,
        current_page=payload.current_page,
        session_id=payload.session_id,
    )


def _resolve_audio_mime(content_type: Optional[str], filename: Optional[str]) -> str:
    clean = (content_type or "").lower().split(";")[0].strip()
    if clean in ALLOWED_AUDIO_MIMES:
        return clean
    fname = (filename or "").lower()
    if fname.endswith(".wav"):
        return "audio/wav"
    if fname.endswith(".webm"):
        return "audio/webm"
    if fname.endswith(".ogg") or fname.endswith(".opus"):
        return "audio/ogg"
    if fname.endswith(".mp3"):
        return "audio/mpeg"
    if fname.endswith(".m4a") or fname.endswith(".mp4"):
        return "audio/mp4"
    return clean or "application/octet-stream"


@router.post(
    "/audio",
    response_model=VoiceConverseResponse,
    status_code=status.HTTP_200_OK,
    summary="Process uploaded microphone audio clip via multimodal Gemini or fallback",
    tags=["voice"],
    dependencies=[Depends(rate_limit("voice_audio", 20, 60, "ip"))],
    responses=make_error_responses(400, 413, 415, 422, 429),
)
async def voice_audio_upload(
    file: UploadFile = File(..., description="Recorded audio clip (.webm, .wav, .ogg, .mp3, .m4a)"),
    language: str = Form("en-IN", description="Language code: en-IN, kn-IN, or hi-IN"),
    current_page: str = Form("/", description="Current frontend pathname"),
    session_id: Optional[str] = Form(None, description="Conversation session ID"),
    db: AsyncSession = Depends(get_db),
) -> VoiceConverseResponse:
    """Accept browser MediaRecorder audio clip without requiring local Whisper/ML weights."""
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(CHUNK_SIZE)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Uploaded audio file exceeds the maximum allowed limit of 10 MB.",
            )
        chunks.append(chunk)

    audio_bytes = b"".join(chunks)
    if not audio_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file cannot be empty",
        )

    effective_mime = _resolve_audio_mime(file.content_type, file.filename)
    validate_audio_format(effective_mime, audio_bytes)

    return await converse_audio(
        db=db,
        audio_bytes=audio_bytes,
        mime_type=effective_mime,
        language=language,
        current_page=current_page,
        session_id=session_id,
    )

