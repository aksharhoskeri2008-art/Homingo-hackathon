"""Per-citizen rate limiting for voice turns (delegates to core rate limiter)."""

from __future__ import annotations

from app.core.rate_limit import global_rate_limiter

_CITIZEN_VOICE_TURNS: dict[int, list[float]] = {}


def check_and_record_voice_turn(
    citizen_id: int,
    max_turns: int = 20,
    window_seconds: float = 60.0,
) -> bool:
    """Check if citizen has exceeded turn limit within window; record turn if allowed."""
    allowed, _, _ = global_rate_limiter.check_and_record(
        name="voice_turn",
        key=f"citizen:{citizen_id}",
        limit=max_turns,
        window_seconds=int(window_seconds),
    )
    return allowed


def get_citizen_voice_turns(citizen_id: int, window_seconds: float = 60.0) -> list[float]:
    """Get recent voice turn timestamps for citizen within window."""
    now = global_rate_limiter.get_time()
    with global_rate_limiter._lock:
        bucket = global_rate_limiter._buckets.get(("voice_turn", f"citizen:{citizen_id}"), [])
        return [t for t in bucket if now - t < window_seconds]

