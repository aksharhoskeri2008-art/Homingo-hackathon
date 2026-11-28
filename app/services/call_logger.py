from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any, Optional
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.pii import mask_pii
import app.db.session as db_session
from app.models.entities import CallSession, CallTurn, Citizen
from app.services.background import spawn
from app.services.summary_service import generate_call_summary
from app.services.webhook_service import deliver_webhook

logger = logging.getLogger(__name__)


async def _generate_summary_and_webhook(session_id: str) -> None:
    """Background task to generate post-call summary and deliver webhook."""
    settings = get_settings()
    try:
        async with db_session.async_session_maker() as db:
            call_session = await db.get(CallSession, session_id)
            if not call_session or call_session.summary_status == "DONE":
                return

            stmt = select(CallTurn).where(CallTurn.session_id == session_id).order_by(CallTurn.ts.asc())
            res = await db.execute(stmt)
            turns = list(res.scalars().all())

            try:
                summary = await generate_call_summary(call_session, turns)
                call_session.summary = summary
                call_session.summary_status = "DONE"
            except Exception as exc:
                logger.warning("Failed to generate summary for call session %s: %s", session_id, exc)
                call_session.summary_status = "FAILED"

            if settings.WEBHOOK_URL:
                call_session.webhook_status = "PENDING"

            await db.commit()

        if settings.WEBHOOK_URL:
            await deliver_webhook(session_id)
    except Exception as exc:
        logger.error("Unhandled error in _generate_summary_and_webhook for %s: %s", session_id, exc)


async def respawn_pending_summaries() -> None:
    """On startup re-spawn summary generation for CallSessions with summary_status PENDING and status ENDED."""
    try:
        async with db_session.async_session_maker() as db:
            stmt = select(CallSession.id).where(
                CallSession.status == "ENDED",
                CallSession.summary_status == "PENDING",
            )
            res = await db.execute(stmt)
            session_ids = list(res.scalars().all())
            for sid in session_ids:
                spawn(_generate_summary_and_webhook(sid), name=f"summary-{sid}")
    except Exception as exc:
        logger.warning("Failed to respawn pending summaries on startup: %s", exc)


class CallLogger:
    """Service managing call sessions, turn audit logging with PII masking, and lifecycle."""

    @staticmethod
    async def start_session(
        db: AsyncSession,
        citizen: Citizen,
        channel: str,
        lang: str = "en",
        session_id: Optional[str] = None,
        citizen_id: Optional[int] = None,
    ) -> Optional[CallSession]:
        """Start or retrieve an active CallSession idempotently, enforcing citizen ownership."""
        cid = citizen_id if citizen_id is not None else citizen.id
        try:
            now = datetime.now(timezone.utc)
            sid = session_id or str(uuid.uuid4())

            stmt = select(CallSession).where(CallSession.id == sid)
            res = await db.execute(stmt)
            existing = res.scalar_one_or_none()

            if existing:
                if existing.citizen_id != cid:
                    logger.warning(
                        "CallLogger.start_session: session %s belongs to citizen %s, refused for citizen %s",
                        sid,
                        existing.citizen_id,
                        cid,
                    )
                    return None

                # Resumed calls: If existing session is ENDED, reopen it
                if existing.status == "ENDED":
                    existing.status = "ACTIVE"
                    existing.ended_at = None
                    existing.end_reason = None
                    existing.summary_status = "NONE"
                    existing.last_activity_at = now
                    await db.commit()
                return existing

            new_session = CallSession(
                id=sid,
                citizen_id=cid,
                channel=channel,
                lang=lang,
                started_at=now,
                last_activity_at=now,
                status="ACTIVE",
                latency_stats={},
                summary_status="NONE",
                webhook_status="NONE",
            )
            db.add(new_session)
            await db.commit()
            return new_session
        except Exception as exc:
            await db.rollback()
            logger.warning("CallLogger.start_session failed: %s", exc)
            return None

    @staticmethod
    async def log_turn(
        db: AsyncSession,
        session_id: str,
        role: str,
        text: str,
        source: str,
        tool_calls: Optional[list[dict[str, Any]]] = None,
        application_ref: Optional[str] = None,
        latency_ms: Optional[dict[str, Any]] = None,
        citizen_id: Optional[int] = None,
    ) -> Optional[CallTurn]:
        """Log a turn to CallTurn with PII masking and update session activity/latency."""
        try:
            now = datetime.now(timezone.utc)
            masked_text = mask_pii(text)

            stmt = select(CallSession).where(CallSession.id == session_id)
            res = await db.execute(stmt)
            session = res.scalar_one_or_none()

            if not session:
                logger.debug(
                    "CallLogger.log_turn: CallSession %s not found, skipping turn log",
                    session_id,
                )
                return None

            if citizen_id is not None and session.citizen_id != citizen_id:
                logger.warning(
                    "CallLogger.log_turn: session %s belongs to citizen %s, refused for citizen %s",
                    session_id,
                    session.citizen_id,
                    citizen_id,
                )
                return None
            session.last_activity_at = now
            if latency_ms:
                stats = dict(session.latency_stats or {})
                turns_list = list(stats.get("turns", []))
                turns_list.append(latency_ms)
                stats["turns"] = turns_list
                stats["last_turn"] = latency_ms
                session.latency_stats = stats

            turn = CallTurn(
                session_id=session_id,
                role=role,
                text=masked_text,
                source=source,
                tool_calls=tool_calls or [],
                application_ref=application_ref,
                ts=now,
            )
            db.add(turn)
            await db.commit()
            return turn
        except Exception as exc:
            await db.rollback()
            logger.warning("CallLogger.log_turn failed for session %s: %s", session_id, exc)
            return None

    @staticmethod
    async def end_session(
        db: AsyncSession,
        session_id: str,
        reason: str = "client",
        citizen_id: Optional[int] = None,
    ) -> Optional[CallSession]:
        """Idempotently end a call session and trigger background summary generation."""
        try:
            stmt = select(CallSession).where(CallSession.id == session_id)
            res = await db.execute(stmt)
            session = res.scalar_one_or_none()

            if not session or session.status == "ENDED":
                if session and citizen_id is not None and session.citizen_id != citizen_id:
                    logger.warning(
                        "CallLogger.end_session: session %s belongs to citizen %s, refused for citizen %s",
                        session_id,
                        session.citizen_id,
                        citizen_id,
                    )
                    return None
                return session

            if citizen_id is not None and session.citizen_id != citizen_id:
                logger.warning(
                    "CallLogger.end_session: session %s belongs to citizen %s, refused for citizen %s",
                    session_id,
                    session.citizen_id,
                    citizen_id,
                )
                return None

            now = datetime.now(timezone.utc)
            session.status = "ENDED"
            session.ended_at = now
            session.end_reason = reason
            session.summary_status = "PENDING"
            await db.commit()

            # Spawn background summary generation
            spawn(_generate_summary_and_webhook(session_id), name=f"summary-{session_id}")

            return session
        except Exception as exc:
            await db.rollback()
            logger.warning("CallLogger.end_session failed for session %s: %s", session_id, exc)
            return None
