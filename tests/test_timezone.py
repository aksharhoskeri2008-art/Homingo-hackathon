"""Tests for timezone fallback and slot conversion."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import zoneinfo

import pytest

import app.core.timezone as app_tz
from app.core.timezone import get_kolkata_tz
from app.services.healthcare_slots import format_slot_time_ist


def test_zoneinfo_normal_behavior() -> None:
    """When zoneinfo is available, get_kolkata_tz returns a valid tzinfo."""
    tz = get_kolkata_tz()
    assert tz is not None

    # 03:30 UTC is 09:00 IST
    dt_utc = datetime(2026, 11, 27, 3, 30, 0, tzinfo=timezone.utc)
    dt_ist = dt_utc.astimezone(tz)
    assert dt_ist.hour == 9
    assert dt_ist.minute == 0


def test_zoneinfo_missing_fallback_and_conversion(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When ZoneInfo raises ZoneInfoNotFoundError, get_kolkata_tz falls back to +05:30 IST.

    Checks:
    - Logs a warning on fallback
    - 09:00 IST converts correctly to 03:30 UTC
    - 03:30 UTC converts correctly to 09:00 IST
    - format_slot_time_ist formats correctly under the fallback
    """
    # Reset warned flag so we can test the warning logging
    monkeypatch.setattr(app_tz, "_warned_zoneinfo_missing", False)

    def mock_zone_info(key: str):
        raise zoneinfo.ZoneInfoNotFoundError(f"No time zone found with key {key}")

    monkeypatch.setattr(zoneinfo, "ZoneInfo", mock_zone_info)

    with caplog.at_level(logging.WARNING):
        tz = get_kolkata_tz()

    # Verify fallback tzinfo has +05:30 offset
    assert tz is not None
    offset = tz.utcoffset(datetime.now(timezone.utc))
    assert offset == timedelta(hours=5, minutes=30)

    # Verify warning was logged
    assert any("Falling back to fixed offset +05:30" in record.message for record in caplog.records)

    # 1. Check 09:00 IST -> 03:30 UTC
    slot_ist = datetime(2026, 11, 27, 9, 0, 0, tzinfo=tz)
    slot_utc = slot_ist.astimezone(timezone.utc)
    assert slot_utc.year == 2026
    assert slot_utc.month == 11
    assert slot_utc.day == 27
    assert slot_utc.hour == 3
    assert slot_utc.minute == 30

    # 2. Check 03:30 UTC -> 09:00 IST
    utc_time = datetime(2026, 11, 27, 3, 30, 0, tzinfo=timezone.utc)
    ist_time = utc_time.astimezone(tz)
    assert ist_time.hour == 9
    assert ist_time.minute == 0

    # 3. Check format_slot_time_ist formatting with fallback tzinfo
    formatted = format_slot_time_ist(utc_time)
    assert "9 AM" in formatted
    assert "Friday 27 November at 9 AM" in formatted

    # Calling a second time should not log duplicate warnings
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        tz2 = get_kolkata_tz()
    assert tz2 is not None
    assert len(caplog.records) == 0
