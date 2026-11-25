from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.assist import AssistRequest, AssistResponse
from app.services.assist_service import AssistService
from app.services.call_logger import CallLogger

router = APIRouter(prefix="/api/v1/assist", tags=["Assist Agent"])
assist_service = AssistService()


@router.post("", response_model=AssistResponse, status_code=status.HTTP_200_OK)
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

    res = await assist_service.process_turn(
        db=db,
        citizen=current_citizen,
        message=payload.message,
        lang=payload.lang,
        session_id=payload.session_id,
    )

    sid = res["session_id"]
    lang = payload.lang or current_citizen.preferred_lang or "en"
    await CallLogger.start_session(db, citizen=current_citizen, channel="chat", lang=lang, session_id=sid)
    await CallLogger.log_turn(db, session_id=sid, role="user", text=payload.message, source="assist")
    await CallLogger.log_turn(
        db,
        session_id=sid,
        role="assistant",
        text=res["reply"],
        source="assist",
        tool_calls=res.get("tool_calls", []),
        application_ref=res.get("application_ref"),
    )

    return AssistResponse(
        reply=res["reply"],
        suggested_actions=res.get("suggested_actions", []),
        application_ref=res.get("application_ref"),
        session_id=res["session_id"],
        mode=res.get("mode", "fallback"),
    )
