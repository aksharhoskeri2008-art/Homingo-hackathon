"""Timezone utilities for India Standard Time (Asia/Kolkata / IST).

Provides a safe getter with fallback to a fixed +05:30 offset on environments
(such as Windows without tzdata installed) where ZoneInfo raises ZoneInfoNotFoundError.
"""

from __future__ import annotations

from datetime import timedelta, timezone, tzinfo
import logging
import zoneinfo

logger = logging.getLogger(__name__)

_warned_zoneinfo_missing = False


def get_kolkata_tz() -> tzinfo:
    """Return tzinfo for Asia/Kolkata.

    Attempts zoneinfo.ZoneInfo("Asia/Kolkata"). If ZoneInfoNotFoundError is raised
    (e.g. on Windows without tzdata), falls back to a fixed offset of +05:30 (IST)
    and logs a single warning.
    """
    global _warned_zoneinfo_missing
    try:
        return zoneinfo.ZoneInfo("Asia/Kolkata")
    except zoneinfo.ZoneInfoNotFoundError:
        if not _warned_zoneinfo_missing:
            logger.warning(
                "ZoneInfo('Asia/Kolkata') not found (tzdata not installed). "
                "Falling back to fixed offset +05:30 (IST)."
            )
            _warned_zoneinfo_missing = True
        return timezone(timedelta(hours=5, minutes=30), "IST")


def __getattr__(name: str) -> tzinfo:
    if name == "KOLKATA_TZ":
        return get_kolkata_tz()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
