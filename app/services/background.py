from __future__ import annotations

import asyncio
from collections.abc import Coroutine
import contextlib
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


def get_background_task_count() -> int:
    """Return count of currently running background tasks."""
    return len(_BACKGROUND_TASKS)


def spawn(coro: Coroutine[Any, Any, Any], name: str | None = None) -> asyncio.Task[Any]:
    """Spawn a background task with strong reference, exception logging, and automatic cleanup."""
    task = asyncio.create_task(coro, name=name)
    _BACKGROUND_TASKS.add(task)

    def _done_callback(t: asyncio.Task[Any]) -> None:
        _BACKGROUND_TASKS.discard(t)
        if not t.cancelled():
            exc = t.exception()
            if exc:
                logger.error("Background task %s failed: %s", t.get_name(), exc, exc_info=exc)

    task.add_done_callback(_done_callback)
    return task


async def wait_for_background_tasks(timeout: float = 5.0) -> None:
    """Wait for all pending background tasks and active sessions to complete within timeout."""
    from app.voice.session import _ACTIVE_SESSIONS

    t0 = time.perf_counter()
    while _BACKGROUND_TASKS or _ACTIVE_SESSIONS:
        remaining = timeout - (time.perf_counter() - t0)
        if remaining <= 0:
            break
        current_tasks = list(_BACKGROUND_TASKS)
        if current_tasks:
            done, _ = await asyncio.wait(current_tasks, timeout=min(remaining, 0.05))
        else:
            await asyncio.sleep(min(remaining, 0.05))

    # Yield briefly to event loop so closing DB connection worker threads finalize their callbacks
    await asyncio.sleep(0.05)


async def shutdown_background_tasks() -> None:
    """Cancel and await all remaining background tasks cleanly during application shutdown."""
    if not _BACKGROUND_TASKS:
        return

    logger.info("Cancelling %d background tasks on shutdown", len(_BACKGROUND_TASKS))

    interrupted_summary_sids: list[str] = []
    for task in list(_BACKGROUND_TASKS):
        name = task.get_name()
        if name and name.startswith("summary-"):
            sid = name.split("summary-", 1)[1]
            if sid:
                interrupted_summary_sids.append(sid)

    for task in list(_BACKGROUND_TASKS):
        task.cancel()

    for task in list(_BACKGROUND_TASKS):
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    _BACKGROUND_TASKS.clear()

    if interrupted_summary_sids:
        try:
            import app.db.session as db_session
            from app.models.entities import CallSession

            async with db_session.async_session_maker() as db:
                for sid in interrupted_summary_sids:
                    session = await db.get(CallSession, sid)
                    if session and session.summary_status != "DONE":
                        session.summary_status = "PENDING"
                await db.commit()
        except Exception as exc:
            logger.warning("Failed to reset summary_status for interrupted CallSessions: %s", exc)
