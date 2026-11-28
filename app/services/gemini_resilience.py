from __future__ import annotations

import asyncio
import inspect
import logging
import random
import re
import time
from typing import Any, Awaitable, Callable, Literal, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)

ErrorCategory = Literal["TRANSIENT", "AUTH", "MODEL_NOT_FOUND", "OTHER"]

PURPOSE_BUDGETS_SECONDS: dict[str, float] = {
    "chat": 8.0,
    "extraction": 20.0,
    "summary": 20.0,
}


def sanitize_text(text: str) -> str:
    """Sanitize any error or log message so API keys and secrets are never exposed."""
    if not text:
        return ""
    settings = get_settings()
    sanitized = text
    if settings.GEMINI_API_KEY:
        sanitized = sanitized.replace(settings.GEMINI_API_KEY, "[REDACTED_KEY]")
    if settings.SARVAM_API_KEY:
        sanitized = sanitized.replace(settings.SARVAM_API_KEY, "[REDACTED_KEY]")
    if settings.OFFICER_API_KEY:
        sanitized = sanitized.replace(settings.OFFICER_API_KEY, "[REDACTED_KEY]")
    if settings.CITIZEN_TOKEN_SECRET:
        sanitized = sanitized.replace(settings.CITIZEN_TOKEN_SECRET, "[REDACTED_SECRET]")

    # Generic patterns for API keys
    sanitized = re.sub(r"AIza[0-9A-Za-z-_]{35}", "[REDACTED_KEY]", sanitized)
    sanitized = re.sub(r"AQ\.[0-9A-Za-z-_]{30,}", "[REDACTED_KEY]", sanitized)
    sanitized = re.sub(r"sk_[0-9A-Za-z-_]{16,}", "[REDACTED_KEY]", sanitized)
    return sanitized


def classify_gemini_error(exc: BaseException) -> ErrorCategory:
    """Classify an exception into TRANSIENT, AUTH, MODEL_NOT_FOUND, or OTHER."""
    status_code: Optional[int] = None

    # Check status_code / code attributes on SDK / HTTP errors
    raw_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if raw_code is not None:
        try:
            status_code = int(raw_code)
        except (ValueError, TypeError):
            status_code = None

    # Check nested response.status_code (e.g. httpx.HTTPStatusError)
    if status_code is None and hasattr(exc, "response"):
        resp = getattr(exc, "response", None)
        raw_code = getattr(resp, "status_code", None)
        if raw_code is not None:
            try:
                status_code = int(raw_code)
            except (ValueError, TypeError):
                status_code = None

    msg = str(exc).lower()

    # Classification by status code
    if status_code in (503, 429, 500, 502, 504):
        return "TRANSIENT"
    if status_code in (401, 403):
        return "AUTH"
    if status_code == 404:
        return "MODEL_NOT_FOUND"
    if status_code == 400:
        if any(w in msg for w in ("api key", "api_key", "invalid api key", "unauthenticated", "key not valid", "credentials")):
            return "AUTH"

    # Known built-in exception types that represent network / transient errors
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionError, OSError)):
        return "TRANSIENT"

    exc_type_name = type(exc).__name__.lower()
    if any(n in exc_type_name for n in ("timeout", "connecterror", "networkerror", "connection")):
        return "TRANSIENT"

    # String inspection on message for SDK error messages without explicit status_code
    if any(
        phrase in msg
        for phrase in (
            "503",
            "unavailable",
            "high demand",
            "429",
            "resource_exhausted",
            "resource exhausted",
            "quota",
            "rate limit",
            "timeout",
            "timed out",
            "connection reset",
            "connection refused",
            "broken pipe",
            "504",
            "gateway timeout",
            "502",
            "bad gateway",
            "500",
            "internal server error",
        )
    ):
        return "TRANSIENT"

    if any(
        phrase in msg
        for phrase in (
            "api_key_invalid",
            "api key not valid",
            "invalid api key",
            "unauthenticated",
            "permission_denied",
            "permission denied",
            "api key expired",
            "401",
            "403",
        )
    ):
        return "AUTH"

    if any(phrase in msg for phrase in ("model not found", "models/", "404", "not_found", "is not found")):
        return "MODEL_NOT_FOUND"

    return "OTHER"


class GeminiResilienceError(Exception):
    """Raised when Gemini resilience attempts are exhausted or skipped."""

    def __init__(self, message: str, category: ErrorCategory = "OTHER", original_error: Optional[BaseException] = None):
        super().__init__(message)
        self.category = category
        self.original_error = original_error


class CircuitBreakerOpenError(GeminiResilienceError):
    """Raised when request is skipped because circuit breaker is open."""

    def __init__(self, message: str = "Gemini circuit breaker is OPEN; request skipped"):
        super().__init__(message, category="TRANSIENT")


class CircuitBreaker:
    """Simple 3-failure sliding circuit breaker with 30s cool-down.

    States:
      - CLOSED: Requests pass through normally.
      - OPEN: After 3 consecutive TRANSIENT failures, requests skip Gemini immediately for 30s.
      - HALF_OPEN: After 30s, one probe request is permitted to check if service recovered.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        cool_down_seconds: float = 30.0,
        time_func: Optional[Callable[[], float]] = None,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.cool_down = cool_down_seconds
        self.time_func = time_func or time.monotonic
        self.failure_count = 0
        self.state: Literal["CLOSED", "OPEN", "HALF_OPEN"] = "CLOSED"
        self.opened_at: Optional[float] = None

    def allow_request(self) -> bool:
        now = self.time_func()
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN":
            if self.opened_at is not None and (now - self.opened_at) >= self.cool_down:
                self.state = "HALF_OPEN"
                logger.info("Gemini circuit breaker entered HALF_OPEN state (probing service).")
                return True
            return False
        if self.state == "HALF_OPEN":
            return True
        return True

    def record_success(self) -> None:
        if self.state in ("OPEN", "HALF_OPEN"):
            logger.info("Gemini circuit breaker CLOSED; normal Gemini requests restored.")
        self.state = "CLOSED"
        self.failure_count = 0
        self.opened_at = None

    def record_failure(self, category: ErrorCategory = "TRANSIENT") -> None:
        if category == "TRANSIENT":
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold or self.state == "HALF_OPEN":
                if self.state != "OPEN":
                    logger.warning(
                        "Gemini circuit breaker OPENED after %d consecutive transient failures. "
                        "Skipping Gemini calls for %.1f seconds.",
                        self.failure_count,
                        self.cool_down,
                    )
                self.state = "OPEN"
                self.opened_at = self.time_func()

    def get_state(self) -> dict[str, Any]:
        return {
            "state": self.state.lower(),
            "failure_count": self.failure_count,
            "cool_down_seconds": self.cool_down,
            "opened_at": self.opened_at,
            "is_available": self.allow_request(),
        }

    def reset(self) -> None:
        self.state = "CLOSED"
        self.failure_count = 0
        self.opened_at = None


# Global singleton circuit breaker instance
_global_circuit_breaker = CircuitBreaker()


def get_circuit_breaker() -> CircuitBreaker:
    """Return the global circuit breaker instance."""
    return _global_circuit_breaker


def set_circuit_breaker(cb: CircuitBreaker) -> None:
    """Set global circuit breaker instance (for testing)."""
    global _global_circuit_breaker
    _global_circuit_breaker = cb


async def _invoke_call(
    make_call: Callable[[str], Awaitable[Any]] | Callable[[], Awaitable[Any]],
    model_name: str,
) -> Any:
    sig = inspect.signature(make_call)
    if len(sig.parameters) > 0:
        return await make_call(model_name)
    return await make_call()  # type: ignore[call-arg]


async def call_with_resilience(
    make_call: Callable[[str], Awaitable[Any]] | Callable[[], Awaitable[Any]],
    *,
    purpose: Literal["chat", "extraction", "summary"] | str,
    circuit_breaker: Optional[CircuitBreaker] = None,
    sleep_func: Optional[Callable[[float], Awaitable[None]]] = None,
    time_func: Optional[Callable[[], float]] = None,
) -> Any:
    """Execute a Gemini call with retry, backoff, jitter, fallback model, and circuit breaker.

    - Purpose budgets: chat=8s, extraction=20s, summary=20s.
    - TRANSIENT errors are retried up to 2 times (backoff 0.5s, then 1.5s with jitter).
    - If primary model exhausts retries, tries GEMINI_FALLBACK_MODEL once (if configured).
    - AUTH and MODEL_NOT_FOUND are never retried and logged once at ERROR level.
    """
    settings = get_settings()
    cb = circuit_breaker or get_circuit_breaker()
    now_fn = time_func or cb.time_func or time.monotonic
    sleep_async = sleep_func or asyncio.sleep

    # Check circuit breaker
    if not cb.allow_request():
        logger.warning("Gemini circuit breaker is OPEN. Skipping Gemini call for purpose '%s'.", purpose)
        raise CircuitBreakerOpenError(
            f"Gemini circuit breaker is OPEN for purpose '{purpose}'. Immediate fallback triggered."
        )

    budget = PURPOSE_BUDGETS_SECONDS.get(purpose, 20.0)
    start_time = now_fn()

    primary_model = settings.GEMINI_MODEL
    fallback_model = settings.GEMINI_FALLBACK_MODEL.strip()

    backoff_delays = [0.5, 1.5]
    max_retries = 2
    last_error: Optional[BaseException] = None
    last_category: ErrorCategory = "OTHER"

    # Attempt loop for primary model: 1 initial attempt + up to 2 retries
    for attempt in range(max_retries + 1):
        # Check budget
        elapsed = now_fn() - start_time
        if elapsed >= budget:
            logger.warning("Gemini time budget exceeded (%.2fs >= %.2fs) for purpose '%s'.", elapsed, budget, purpose)
            break

        try:
            result = await _invoke_call(make_call, primary_model)
            cb.record_success()
            return result
        except BaseException as exc:
            last_error = exc
            category = classify_gemini_error(exc)
            last_category = category

            if category in ("AUTH", "MODEL_NOT_FOUND"):
                # Never retry configuration / auth errors; log once at ERROR level
                logger.error(
                    "Gemini call unrecoverable failure [%s] for purpose '%s': %s (no retry)",
                    category,
                    purpose,
                    sanitize_text(str(exc)),
                )
                cb.record_failure(category)
                raise GeminiResilienceError(
                    f"Gemini unrecoverable error [{category}]: {sanitize_text(str(exc))}",
                    category=category,
                    original_error=exc,
                ) from exc

            if category == "TRANSIENT":
                cb.record_failure("TRANSIENT")

                # If we have retries left and budget allows, sleep and retry
                if attempt < max_retries:
                    base_delay = backoff_delays[attempt]
                    # Jitter between -0.05 and +0.1s, bounded >= 0.1s
                    jitter = random.uniform(0.0, 0.15)
                    delay = max(0.1, base_delay + jitter)

                    time_left = budget - (now_fn() - start_time)
                    if delay > time_left:
                        logger.warning(
                            "Insufficient budget remaining (%.2fs < %.2fs) to retry Gemini [%s] for purpose '%s'.",
                            time_left,
                            delay,
                            category,
                            purpose,
                        )
                        break

                    logger.info(
                        "Gemini transient failure [%s] on attempt %d for purpose '%s'. Retrying in %.2fs: %s",
                        category,
                        attempt + 1,
                        purpose,
                        delay,
                        sanitize_text(str(exc)),
                    )
                    await sleep_async(delay)
                    continue
                else:
                    logger.warning(
                        "Gemini primary model exhausted %d retries [%s] for purpose '%s'.",
                        max_retries,
                        category,
                        purpose,
                    )
                    break
            else:
                # category == "OTHER"
                logger.warning(
                    "Gemini non-transient error [%s] for purpose '%s': %s",
                    category,
                    purpose,
                    sanitize_text(str(exc)),
                )
                raise GeminiResilienceError(
                    f"Gemini non-transient error: {sanitize_text(str(exc))}",
                    category="OTHER",
                    original_error=exc,
                ) from exc

    # If primary model exhausted transient retries and fallback model is configured, try it once
    if fallback_model and fallback_model != primary_model:
        time_left = budget - (now_fn() - start_time)
        if time_left > 0.5:
            logger.info(
                "Attempting fallback model '%s' for purpose '%s' (time left: %.2fs).",
                fallback_model,
                purpose,
                time_left,
            )
            try:
                result = await _invoke_call(make_call, fallback_model)
                cb.record_success()
                return result
            except BaseException as exc:
                last_error = exc
                category = classify_gemini_error(exc)
                last_category = category
                if category == "TRANSIENT":
                    cb.record_failure("TRANSIENT")
                elif category in ("AUTH", "MODEL_NOT_FOUND"):
                    logger.error(
                        "Gemini fallback model unrecoverable failure [%s] for purpose '%s': %s",
                        category,
                        purpose,
                        sanitize_text(str(exc)),
                    )
                    cb.record_failure(category)
                    raise GeminiResilienceError(
                        f"Gemini fallback model unrecoverable error [{category}]: {sanitize_text(str(exc))}",
                        category=category,
                        original_error=exc,
                    ) from exc

                logger.warning(
                    "Gemini fallback model '%s' failed [%s] for purpose '%s': %s",
                    fallback_model,
                    category,
                    purpose,
                    sanitize_text(str(exc)),
                )

    # All attempts exhausted
    err_msg = sanitize_text(str(last_error)) if last_error else "Time budget exceeded"
    raise GeminiResilienceError(
        f"Gemini resilience exhausted for purpose '{purpose}' [{last_category}]: {err_msg}",
        category=last_category,
        original_error=last_error,
    )
