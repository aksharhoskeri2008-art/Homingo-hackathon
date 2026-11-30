"""Daily budget cost guard for LLM (Gemini) and Voice (Sarvam) API calls."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import threading
from typing import Any, Callable, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class CostGuard:
    """Thread-safe daily call tracker enforcing LLM_DAILY_CALL_LIMIT and VOICE_DAILY_TURN_LIMIT."""

    def __init__(self, time_func: Optional[Callable[[], float]] = None) -> None:
        self._lock = threading.Lock()
        self._time_func = time_func or (lambda: datetime.now(timezone.utc).timestamp())
        now_dt = datetime.fromtimestamp(self._time_func(), tz=timezone.utc)
        self._current_date = now_dt.strftime("%Y-%m-%d")
        self._llm_calls_today = 0
        self._voice_turns_today = 0

    def set_time_func(self, fn: Optional[Callable[[], float]]) -> None:
        with self._lock:
            self._time_func = fn or (lambda: datetime.now(timezone.utc).timestamp())
            self._check_and_rollover_locked()

    def reset(self) -> None:
        with self._lock:
            now_dt = datetime.fromtimestamp(self._time_func(), tz=timezone.utc)
            self._current_date = now_dt.strftime("%Y-%m-%d")
            self._llm_calls_today = 0
            self._voice_turns_today = 0

    def _check_and_rollover_locked(self) -> None:
        now_dt = datetime.fromtimestamp(self._time_func(), tz=timezone.utc)
        today_str = now_dt.strftime("%Y-%m-%d")
        if today_str != self._current_date:
            logger.info("CostGuard daily rollover: resetting counts for %s (was %s)", today_str, self._current_date)
            self._current_date = today_str
            self._llm_calls_today = 0
            self._voice_turns_today = 0

    def can_call_llm(self) -> bool:
        settings = get_settings()
        limit = settings.LLM_DAILY_CALL_LIMIT
        if limit <= 0:
            return True

        with self._lock:
            self._check_and_rollover_locked()
            return self._llm_calls_today < limit

    def record_llm_call(self) -> int:
        with self._lock:
            self._check_and_rollover_locked()
            self._llm_calls_today += 1
            return self._llm_calls_today

    def can_call_voice(self) -> bool:
        settings = get_settings()
        limit = settings.VOICE_DAILY_TURN_LIMIT
        if limit <= 0:
            return True

        with self._lock:
            self._check_and_rollover_locked()
            return self._voice_turns_today < limit

    def record_voice_turn(self) -> int:
        with self._lock:
            self._check_and_rollover_locked()
            self._voice_turns_today += 1
            return self._voice_turns_today

    def get_stats(self) -> dict[str, Any]:
        settings = get_settings()
        with self._lock:
            self._check_and_rollover_locked()
            llm_limit = settings.LLM_DAILY_CALL_LIMIT
            voice_limit = settings.VOICE_DAILY_TURN_LIMIT
            return {
                "date": self._current_date,
                "llm_calls_today": self._llm_calls_today,
                "llm_daily_limit": llm_limit,
                "llm_limit_reached": (llm_limit > 0 and self._llm_calls_today >= llm_limit),
                "voice_turns_today": self._voice_turns_today,
                "voice_daily_limit": voice_limit,
                "voice_limit_reached": (voice_limit > 0 and self._voice_turns_today >= voice_limit),
            }


cost_guard = CostGuard()
