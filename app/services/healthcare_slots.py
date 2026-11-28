from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timezone import get_kolkata_tz
from app.models.entities import HealthcareFacility, HealthcareSlot

SLOT_HOURS = [9, 10, 11, 12, 14, 15, 16]  # 09:00 - 16:00 Asia/Kolkata except 13:00


def __getattr__(name: str):
    if name == "KOLKATA_TZ":
        return get_kolkata_tz()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def format_slot_time_ist(dt_utc: datetime) -> str:
    """Format a UTC slot time in spoken-friendly / display IST format.

    Example: 'Wednesday 25 November at 10 AM'
    """
    if not dt_utc.tzinfo:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    kolkata_tz = get_kolkata_tz()
    ist_dt = dt_utc.astimezone(kolkata_tz)
    hour_str = ist_dt.strftime("%I").lstrip("0")
    if ist_dt.minute == 0:
        time_str = f"{hour_str} {ist_dt.strftime('%p')}"
    else:
        time_str = f"{hour_str}:{ist_dt.strftime('%M %p')}"
    # Strip leading zero on day if present (e.g. 05 -> 5 or keep %d)
    day_str = ist_dt.strftime("%d").lstrip("0")
    month_str = ist_dt.strftime("%B")
    weekday_str = ist_dt.strftime("%A")
    return f"{weekday_str} {day_str} {month_str} at {time_str}"


async def ensure_future_slots(db: AsyncSession, days: int = 7) -> int:
    """Idempotently generate slots for each facility and specialty.

    Hourly 09:00-16:00 Asia/Kolkata except 13:00.
    Capacity: 2 (1 for CLINIC).
    Skips past times.
    """
    now_utc = datetime.now(timezone.utc)
    kolkata_tz = get_kolkata_tz()
    today_ist = now_utc.astimezone(kolkata_tz).date()

    # 1. Fetch all facilities
    fac_res = await db.execute(select(HealthcareFacility))
    facilities = fac_res.scalars().all()
    if not facilities:
        return 0

    facility_ids = [f.id for f in facilities]

    # 2. Pre-fetch existing slots in the target time window to guarantee idempotency
    start_window_utc = now_utc - timedelta(hours=1)
    end_window_utc = (datetime(today_ist.year, today_ist.month, today_ist.day, 23, 59, 59, tzinfo=kolkata_tz) + timedelta(days=days)).astimezone(timezone.utc)

    existing_slots_stmt = select(
        HealthcareSlot.facility_id,
        HealthcareSlot.specialty,
        HealthcareSlot.slot_time,
    ).where(
        HealthcareSlot.facility_id.in_(facility_ids),
        HealthcareSlot.slot_time >= start_window_utc,
        HealthcareSlot.slot_time <= end_window_utc,
    )
    existing_rows = (await db.execute(existing_slots_stmt)).all()
    existing_keys: set[tuple[int, str, datetime]] = {
        (r[0], r[1], r[2] if r[2].tzinfo else r[2].replace(tzinfo=timezone.utc))
        for r in existing_rows
    }

    new_slots: list[HealthcareSlot] = []

    for fac in facilities:
        capacity = 1 if fac.facility_type == "CLINIC" else 2
        specs = fac.specialties or []
        for spec in specs:
            for day_offset in range(days):
                target_date = today_ist + timedelta(days=day_offset)
                for hour in SLOT_HOURS:
                    slot_ist = datetime(
                        target_date.year,
                        target_date.month,
                        target_date.day,
                        hour,
                        0,
                        0,
                        tzinfo=kolkata_tz,
                    )
                    slot_utc = slot_ist.astimezone(timezone.utc)

                    # Skip past times
                    if slot_utc <= now_utc:
                        continue

                    key = (fac.id, spec, slot_utc)
                    if key in existing_keys:
                        continue

                    slot = HealthcareSlot(
                        facility_id=fac.id,
                        specialty=spec,
                        slot_time=slot_utc,
                        capacity=capacity,
                        booked=0,
                    )
                    new_slots.append(slot)
                    existing_keys.add(key)

    if new_slots:
        db.add_all(new_slots)
        await db.commit()

    return len(new_slots)
