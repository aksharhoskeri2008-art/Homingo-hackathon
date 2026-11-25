from __future__ import annotations

import asyncio
from collections.abc import Coroutine
import contextlib
import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

_BACKGROUND_TASKS: set[asyncio.Task[Any]] = set()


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
    """Wait for all pending background tasks to complete within timeout. Useful in tests."""
    t0 = time.perf_counter()
    while _BACKGROUND_TASKS:
        remaining = timeout - (time.perf_counter() - t0)
        if remaining <= 0:
            break
        # Take snapshot of current tasks
        current_tasks = list(_BACKGROUND_TASKS)
        if not current_tasks:
            break
        done, _ = await asyncio.wait(current_tasks, timeout=min(remaining, 0.1))


async def shutdown_background_tasks() -> None:
    """Cancel and await all remaining background tasks cleanly during application shutdown."""
    if not _BACKGROUND_TASKS:
        return

    logger.info("Cancelling %d background tasks on shutdown", len(_BACKGROUND_TASKS))
    for task in list(_BACKGROUND_TASKS):
        task.cancel()

    for task in list(_BACKGROUND_TASKS):
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task

    _BACKGROUND_TASKS.clear()
