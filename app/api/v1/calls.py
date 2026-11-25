from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import CallSession, Citizen
from app.services.call_logger import CallLogger

router = APIRouter(prefix="/api/v1/calls", tags=["Calls"])


@router.get("")
async def list_citizen_calls(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List authenticated citizen's own call sessions, paginated, newest first."""
    # Count total
    count_stmt = select(func.count(CallSession.id)).where(CallSession.citizen_id == current_citizen.id)
    total = (await db.execute(count_stmt)).scalar() or 0

    # Query sessions
    stmt = (
        select(CallSession)
        .options(selectinload(CallSession.turns))
        .where(CallSession.citizen_id == current_citizen.id)
        .order_by(CallSession.started_at.desc())
        .offset(offset)
        .limit(limit)
    )
    res = await db.execute(stmt)
    sessions = res.scalars().all()

    items = [
        {
            "id": s.id,
            "citizen_id": s.citizen_id,
            "channel": s.channel,
            "lang": s.lang,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "last_activity_at": s.last_activity_at.isoformat() if s.last_activity_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "status": s.status,
            "end_reason": s.end_reason,
            "turn_count": len(s.turns),
            "summary": s.summary,
            "summary_status": s.summary_status,
            "webhook_status": s.webhook_status,
        }
        for s in sessions
    ]

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{call_id}")
async def get_citizen_call(
    call_id: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Get single call session detail with ordered masked turns for authenticated citizen."""
    stmt = (
        select(CallSession)
        .options(selectinload(CallSession.turns))
        .where(CallSession.id == call_id)
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()

    if not session or session.citizen_id != current_citizen.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call session not found",
        )

    # Sort turns by ts
    sorted_turns = sorted(session.turns, key=lambda t: t.ts)

    return {
        "id": session.id,
        "citizen_id": session.citizen_id,
        "channel": session.channel,
        "lang": session.lang,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "last_activity_at": session.last_activity_at.isoformat() if session.last_activity_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "status": session.status,
        "end_reason": session.end_reason,
        "turn_count": len(sorted_turns),
        "latency_stats": session.latency_stats,
        "summary": session.summary,
        "summary_status": session.summary_status,
        "webhook_status": session.webhook_status,
        "turns": [
            {
                "id": t.id,
                "session_id": t.session_id,
                "role": t.role,
                "text": t.text,
                "ts": t.ts.isoformat() if t.ts else None,
                "tool_calls": t.tool_calls,
                "application_ref": t.application_ref,
                "source": t.source,
            }
            for t in sorted_turns
        ],
    }


@router.post("/{call_id}/end")
async def end_citizen_call(
    call_id: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Explicitly end citizen's own call session (reason='client')."""
    stmt = select(CallSession).where(CallSession.id == call_id)
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()

    if not session or session.citizen_id != current_citizen.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call session not found",
        )

    ended_session = await CallLogger.end_session(db, session_id=call_id, reason="client")
    sess = ended_session or session

    return {
        "id": sess.id,
        "status": sess.status,
        "ended_at": sess.ended_at.isoformat() if sess.ended_at else None,
        "end_reason": sess.end_reason,
        "summary_status": sess.summary_status,
    }
