from __future__ import annotations

import asyncio
import contextlib
from datetime import datetime, timedelta, timezone
import logging
from typing import Optional

from sqlalchemy import select

from app.core.config import get_settings
import app.db.session as db_session
from app.models.entities import CallSession
from app.services.call_logger import CallLogger

logger = logging.getLogger(__name__)

_SWEEPER_TASK: Optional[asyncio.Task] = None


async def sweep_idle_sessions(idle_minutes: Optional[float] = None) -> int:
    """Find active sessions idle for more than idle_minutes and end them with reason='idle'."""
    settings = get_settings()
    if idle_minutes is None:
        idle_minutes = float(getattr(settings, "CALL_IDLE_MINUTES", 30))
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=idle_minutes)

    async with db_session.async_session_maker() as db:
        stmt = select(CallSession).where(
            CallSession.status == "ACTIVE",
            CallSession.last_activity_at < cutoff,
        )
        res = await db.execute(stmt)
        idle_sessions = list(res.scalars().all())

        for s in idle_sessions:
            logger.info("Sweeper: ending idle session %s (last active: %s)", s.id, s.last_activity_at)
            await CallLogger.end_session(db, session_id=s.id, reason="idle")

        return len(idle_sessions)


async def _sweeper_loop() -> None:
    """Periodically sweep for idle CallSessions and transition them to ENDED."""
    settings = get_settings()
    interval = float(getattr(settings, "SWEEPER_INTERVAL_SECONDS", 60))

    while True:
        try:
            await asyncio.sleep(interval)
            await sweep_idle_sessions()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Error in call sweeper loop: %s", exc)


def is_sweeper_running() -> bool:
    """Return whether the background sweeper task is currently running."""
    return _SWEEPER_TASK is not None and not _SWEEPER_TASK.done()


def start_call_sweeper() -> None:
    """Start the background idle session sweeper task."""
    global _SWEEPER_TASK
    if _SWEEPER_TASK is None or _SWEEPER_TASK.done():
        _SWEEPER_TASK = asyncio.create_task(_sweeper_loop(), name="call-sweeper")


async def stop_call_sweeper() -> None:
    """Cancel and cleanly await the sweeper task."""
    global _SWEEPER_TASK
    if _SWEEPER_TASK and not _SWEEPER_TASK.done():
        _SWEEPER_TASK.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await _SWEEPER_TASK
    _SWEEPER_TASK = None
