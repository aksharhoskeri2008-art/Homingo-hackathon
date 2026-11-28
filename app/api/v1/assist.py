from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.guardrails import sanitize_input_text
from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.assist import AssistRequest, AssistResponse
from app.schemas.error import make_error_responses
from app.services.assist_service import AssistService
from app.services.call_logger import CallLogger

router = APIRouter(prefix="/api/v1/assist", tags=["assist"])
assist_service = AssistService()


@router.post(
    "",
    response_model=AssistResponse,
    status_code=status.HTTP_200_OK,
    summary="Multilingual AI assistant chat turn",
    tags=["assist"],
    dependencies=[Depends(rate_limit("assist", 30, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 422, 429),
)
async def assist_chat(
    payload: AssistRequest,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> AssistResponse:
    """Citizen assistant chatbot driven by Gemini function calling or deterministic fallback."""
    # Authorization: Citizen can only chat as themselves
    if current_citizen.id != payload.citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only query the assistant for your own citizen profile",
        )

    clean_message = sanitize_input_text(payload.message)
    res = await assist_service.process_turn(
        db=db,
        citizen=current_citizen,
        message=clean_message,
        lang=payload.lang,
        session_id=payload.session_id,
    )

    sid = res["session_id"]
    lang = payload.lang or current_citizen.preferred_lang or "en"
    turn_source = "guard" if res.get("mode") == "guard" else "assist"
    await CallLogger.start_session(db, citizen=current_citizen, channel="chat", lang=lang, session_id=sid)
    await CallLogger.log_turn(db, session_id=sid, role="user", text=clean_message, source="assist", citizen_id=current_citizen.id)
    await CallLogger.log_turn(
        db,
        session_id=sid,
        role="assistant",
        text=res["reply"],
        source=turn_source,
        tool_calls=res.get("tool_calls", []),
        application_ref=res.get("application_ref"),
        citizen_id=current_citizen.id,
    )

    return AssistResponse(
        reply=res["reply"],
        suggested_actions=res.get("suggested_actions", []),
        application_ref=res.get("application_ref"),
        session_id=res["session_id"],
        mode=res.get("mode", "fallback"),
    )
