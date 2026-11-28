from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import random
import re
import string
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.entities import (
    AppointmentEvent,
    Citizen,
    HealthcareAppointment,
    HealthcareFacility,
    HealthcareSlot,
    Notification,
)
from app.schemas.healthcare import (
    AppointmentOut,
    FacilityOut,
    SlotOut,
)
from app.core.timezone import get_kolkata_tz
from app.services.consent_service import has_consent, record_consent
from app.services.healthcare_slots import format_slot_time_ist
from app.services.rule_engine import evaluate_eligibility
from app.services.vault_service import get_citizen_vault

_PINCODE_REGEX = re.compile(r"^\d{6}$")


def _slot_to_schema(slot: HealthcareSlot) -> SlotOut:
    slot_utc = slot.slot_time if slot.slot_time.tzinfo else slot.slot_time.replace(tzinfo=timezone.utc)
    return SlotOut(
        id=slot.id,
        facility_id=slot.facility_id,
        specialty=slot.specialty,
        slot_time=slot_utc,
        slot_time_ist=format_slot_time_ist(slot_utc),
        capacity=slot.capacity,
        booked=slot.booked,
        available_capacity=max(0, slot.capacity - slot.booked),
    )


def _appointment_to_schema(
    app: HealthcareAppointment,
    facility_name: Optional[str] = None,
    scheme_status: Optional[str] = None,
) -> AppointmentOut:
    slot_utc = app.slot_time if app.slot_time.tzinfo else app.slot_time.replace(tzinfo=timezone.utc)
    fac_name = facility_name
    if not fac_name:
        fac = app.__dict__.get("facility")
        if fac:
            fac_name = fac.name
    return AppointmentOut(
        id=app.id,
        ref_no=app.ref_no,
        citizen_id=app.citizen_id,
        facility_id=app.facility_id,
        facility_name=fac_name,
        slot_id=app.slot_id,
        specialty=app.specialty,
        slot_time=slot_utc,
        slot_time_ist=format_slot_time_ist(slot_utc),
        health_scheme_applied=app.health_scheme_applied,
        scheme_status=scheme_status,
        status=app.status,  # type: ignore[arg-type]
        cancelled_at=app.cancelled_at,
        created_at=app.created_at,
    )


async def search_facilities(
    db: AsyncSession,
    pincode: Optional[str] = None,
    specialty: Optional[str] = None,
    limit: int = 10,
) -> list[FacilityOut]:
    """Search healthcare facilities with proximity ordering and next available slots.

    Ordering:
    1. Exact pincode match
    2. Same first 3 digits prefix match
    3. Others
    Max results: limit (max 10)
    Each facility includes next_available_slots (up to 3) where slot_time > now + 30 mins and booked < capacity.
    """
    clean_pincode = pincode.strip() if pincode else None
    clean_spec = specialty.strip().lower() if specialty else None
    lim = max(1, min(10, limit))

    # Fetch all facilities
    stmt = select(HealthcareFacility).options(selectinload(HealthcareFacility.slots))
    res = await db.execute(stmt)
    all_facilities = res.scalars().all()

    # Filter by specialty if provided
    matching_facilities: list[HealthcareFacility] = []
    for fac in all_facilities:
        if clean_spec:
            fac_specs = [s.lower() for s in fac.specialties or []]
            if clean_spec not in fac_specs:
                continue
        matching_facilities.append(fac)

    # Sort by pincode proximity: exact first, then 3-digit prefix, then others
    def sort_key(fac: HealthcareFacility) -> tuple[int, int, str]:
        if not clean_pincode:
            return (0, 0, fac.name)
        if fac.pincode == clean_pincode:
            return (0, 0, fac.name)
        elif len(clean_pincode) >= 3 and fac.pincode.startswith(clean_pincode[:3]):
            return (1, 0, fac.name)
        return (2, 0, fac.name)

    matching_facilities.sort(key=sort_key)
    selected_facilities = matching_facilities[:lim]

    now_utc = datetime.now(timezone.utc)
    threshold_utc = now_utc + timedelta(minutes=30)

    results: list[FacilityOut] = []
    for fac in selected_facilities:
        # Compute available future slots
        future_slots: list[HealthcareSlot] = [
            s
            for s in fac.slots
            if (s.slot_time if s.slot_time.tzinfo else s.slot_time.replace(tzinfo=timezone.utc)) > threshold_utc
            and s.booked < s.capacity
            and (clean_spec is None or s.specialty.lower() == clean_spec)
        ]
        future_slots.sort(key=lambda s: s.slot_time)

        next_3 = [_slot_to_schema(s) for s in future_slots[:3]]
        slots_avail_count = sum(max(0, s.capacity - s.booked) for s in future_slots)

        results.append(
            FacilityOut(
                id=fac.id,
                name=fac.name,
                facility_type=fac.facility_type,  # type: ignore[arg-type]
                pincode=fac.pincode,
                specialties=fac.specialties,
                slots_available=slots_avail_count,
                next_available_slots=next_3,
            )
        )

    return results


async def list_slots(
    db: AsyncSession,
    facility_id: int,
    specialty: Optional[str] = None,
    date_str: Optional[str] = None,
) -> list[SlotOut]:
    """List available upcoming slots for a facility, optionally filtered by specialty and IST date."""
    now_utc = datetime.now(timezone.utc)
    threshold_utc = now_utc + timedelta(minutes=30)

    stmt = select(HealthcareSlot).where(
        HealthcareSlot.facility_id == facility_id,
        HealthcareSlot.slot_time > threshold_utc,
        HealthcareSlot.booked < HealthcareSlot.capacity,
    )
    if specialty:
        stmt = stmt.where(HealthcareSlot.specialty == specialty.strip().lower())

    stmt = stmt.order_by(HealthcareSlot.slot_time.asc())
    slots = (await db.execute(stmt)).scalars().all()

    kolkata_tz = get_kolkata_tz()
    results: list[SlotOut] = []
    for s in slots:
        slot_utc = s.slot_time if s.slot_time.tzinfo else s.slot_time.replace(tzinfo=timezone.utc)
        if date_str:
            slot_ist_date = slot_utc.astimezone(kolkata_tz).strftime("%Y-%m-%d")
            if slot_ist_date != date_str.strip():
                continue
        results.append(_slot_to_schema(s))

    return results


async def book_appointment(
    db: AsyncSession,
    citizen: Citizen,
    slot_id: int,
    specialty: Optional[str] = None,
    channel: str = "api",
    idempotency_key: Optional[str] = None,
    transcript_snippet: Optional[str] = None,
) -> tuple[HealthcareAppointment, bool, Optional[str]]:
    """Book a healthcare appointment atomically with concurrency safety, consent, and eligibility check.

    Returns:
        tuple[HealthcareAppointment, is_created: bool, scheme_status: Optional[str]]
    """
    # 1. Retrieve Slot first (single source of truth for specialty and timing)
    slot_stmt = (
        select(HealthcareSlot)
        .where(HealthcareSlot.id == slot_id)
        .options(selectinload(HealthcareSlot.facility))
    )
    slot = (await db.execute(slot_stmt)).scalar_one_or_none()
    if slot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Healthcare slot {slot_id} not found",
        )

    clean_spec = specialty.strip().lower() if specialty else None
    slot_spec = slot.specialty.lower().strip()
    if clean_spec is not None and clean_spec != slot_spec:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Specialty mismatch: requested '{specialty}' does not match slot specialty '{slot.specialty}'",
        )

    # 2. Consent Validation / Auto-recording
    consented = await has_consent(db, citizen_id=citizen.id, purpose="healthcare")
    if channel in ("assist", "voice"):
        if not consented:
            masked_snippet = transcript_snippet or f"Voice booking appointment for {slot.specialty}"
            await record_consent(
                db=db,
                citizen_id=citizen.id,
                purpose="healthcare",
                evidence=masked_snippet,
            )
    else:
        if not consented:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Consent required: Citizen has not consented to share vault documents for 'healthcare' purpose.",
            )

    # 3. Idempotency Check with request hash
    req_hash = hashlib.sha256(f"{slot.id}:{slot.specialty}".encode()).hexdigest()
    if idempotency_key:
        clean_key = idempotency_key.strip()
        if len(clean_key) > 64:
            raise HTTPException(
                status_code=422,
                detail="Idempotency-Key must not exceed 64 characters",
            )
        existing_stmt = select(HealthcareAppointment).where(
            HealthcareAppointment.citizen_id == citizen.id,
            HealthcareAppointment.idempotency_key == clean_key,
        ).options(
            selectinload(HealthcareAppointment.facility),
            selectinload(HealthcareAppointment.slot),
        )
        existing_app = (await db.execute(existing_stmt)).scalar_one_or_none()
        if existing_app is not None:
            if existing_app.slot_id != slot_id or (
                existing_app.idempotency_hash and existing_app.idempotency_hash != req_hash
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Idempotency-Key reused with a different request",
                )
            return existing_app, False, None

    kolkata_tz = get_kolkata_tz()
    now_utc = datetime.now(timezone.utc)
    slot_time_utc = slot.slot_time if slot.slot_time.tzinfo else slot.slot_time.replace(tzinfo=timezone.utc)
    slot_ist_date = slot_time_utc.astimezone(kolkata_tz).strftime("%Y-%m-%d")

    # 4. Timing Validation (reject past or < 30 minutes ahead)
    if slot_time_utc <= now_utc + timedelta(minutes=30):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Slot is in the past or less than 30 minutes ahead",
        )

    # 5. Duplicate Booking Pre-Check:
    # Reject when citizen already has a BOOKED appointment for same specialty on same Asia/Kolkata day, or same slot.
    dup_stmt = select(HealthcareAppointment).where(
        HealthcareAppointment.citizen_id == citizen.id,
        HealthcareAppointment.status == "BOOKED",
    )
    dup_res = await db.execute(dup_stmt)
    existing_active = dup_res.scalars().all()

    for act in existing_active:
        if act.slot_id == slot_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DUPLICATE_APPOINTMENT",
                    "message": "You already have a booked appointment for this slot",
                    "ref_no": act.ref_no,
                    "existing_ref_no": act.ref_no,
                },
            )
        act_utc = act.slot_time if act.slot_time.tzinfo else act.slot_time.replace(tzinfo=timezone.utc)
        act_ist_date = act.ist_date or act_utc.astimezone(kolkata_tz).strftime("%Y-%m-%d")
        if act.specialty.lower() == slot_spec and act_ist_date == slot_ist_date:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DUPLICATE_APPOINTMENT",
                    "message": f"You already have a booked appointment for {slot.specialty} on {slot_ist_date}",
                    "ref_no": act.ref_no,
                    "existing_ref_no": act.ref_no,
                },
            )

    # 6. Reserve Capacity with ONE Conditional Statement
    upd_stmt = (
        update(HealthcareSlot)
        .where(
            HealthcareSlot.id == slot_id,
            HealthcareSlot.booked < HealthcareSlot.capacity,
        )
        .values(booked=HealthcareSlot.booked + 1)
    )
    upd_res = await db.execute(upd_stmt)
    if upd_res.rowcount == 0:
        # Slot is full! Query up to 3 alternatives
        alt_stmt = (
            select(HealthcareSlot)
            .options(selectinload(HealthcareSlot.facility))
            .where(
                HealthcareSlot.specialty == slot.specialty,
                HealthcareSlot.slot_time > now_utc + timedelta(minutes=30),
                HealthcareSlot.booked < HealthcareSlot.capacity,
                HealthcareSlot.id != slot_id,
            )
            .order_by(HealthcareSlot.slot_time.asc())
            .limit(3)
        )
        alt_slots = (await db.execute(alt_stmt)).scalars().all()
        alternatives = [
            {
                "slot_id": s.id,
                "facility_id": s.facility_id,
                "facility_name": s.facility.name if s.facility else "Primary Healthcare Centre",
                "slot_time": (
                    s.slot_time if s.slot_time.tzinfo else s.slot_time.replace(tzinfo=timezone.utc)
                ).isoformat(),
                "slot_time_ist": format_slot_time_ist(s.slot_time),
                "available_capacity": max(0, s.capacity - s.booked),
            }
            for s in alt_slots
        ]
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SLOT_FULL",
                "message": "The requested appointment slot is full. Please choose another time.",
                "alternatives": alternatives,
            },
        )

    # 7. Generate Collision-Resistant Reference Number: APT-YYYYMMDD-XXXX
    date_tag = slot_time_utc.astimezone(kolkata_tz).strftime("%Y%m%d")
    ref_no = ""
    for _ in range(5):
        random_suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=4))
        cand_ref = f"APT-{date_tag}-{random_suffix}"
        chk_res = await db.execute(
            select(func.count()).select_from(HealthcareAppointment).where(HealthcareAppointment.ref_no == cand_ref)
        )
        if (chk_res.scalar() or 0) == 0:
            ref_no = cand_ref
            break
    if not ref_no:
        ref_no = f"APT-{date_tag}-{random.randint(1000, 9999)}"

    # 8. Evaluate AYUSHMAN_LITE from Verified Vault (never trust client)
    vault = await get_citizen_vault(db, citizen.id)
    verified_doc_types = [d["doc_type"] for d in vault.get("documents", []) if d.get("status") == "VERIFIED"]
    health_scheme_applied: Optional[str] = None
    scheme_status: Optional[str] = None

    if "aadhaar" in verified_doc_types and "income" in verified_doc_types:
        eval_result = evaluate_eligibility(
            scheme_code="AYUSHMAN_LITE",
            vault_profile=vault.get("verified_profile", {}),
            verified_doc_types=verified_doc_types,
            vault_documents=vault.get("documents", []),
            profile_sources=vault.get("profile_sources"),
        )
        scheme_status = eval_result.get("status")
        if scheme_status == "AUTO_APPROVED":
            health_scheme_applied = "AYUSHMAN_LITE"

    # 9. Create Appointment and Commit with Concurrency / Race Safety
    citizen_id_val = citizen.id
    slot_id_val = slot.id
    slot_spec_val = slot.specialty
    slot_fac_id_val = slot.facility_id
    facility_name = slot.facility.name if slot.facility else "Primary Healthcare Centre"

    appointment = HealthcareAppointment(
        ref_no=ref_no,
        citizen_id=citizen_id_val,
        facility_id=slot_fac_id_val,
        slot_id=slot_id_val,
        specialty=slot_spec_val,
        slot_time=slot_time_utc,
        ist_date=slot_ist_date,
        health_scheme_applied=health_scheme_applied,
        status="BOOKED",
        idempotency_key=idempotency_key.strip() if idempotency_key else None,
        idempotency_hash=req_hash,
    )
    db.add(appointment)

    try:
        await db.flush()

        # 10. Create AppointmentEvent
        actor_name = "citizen" if channel in ("api", "assist", "voice") else channel
        event = AppointmentEvent(
            appointment_id=appointment.id,
            action="BOOKED",
            actor=actor_name,
            details={
                "channel": channel,
                "slot_id": slot_id_val,
                "specialty": slot_spec_val,
                "health_scheme_applied": health_scheme_applied,
                "scheme_status": scheme_status,
                "transcript_snippet": transcript_snippet,
            },
        )
        db.add(event)

        # 11. Create Notification
        slot_str_ist = format_slot_time_ist(slot_time_utc)
        notif = Notification(
            citizen_id=citizen_id_val,
            type="APPOINTMENT_BOOKED",
            message=f"Appointment booked at {facility_name} for {slot_spec_val} on {slot_str_ist}. Reference: {ref_no}.",
        )
        db.add(notif)

        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        # Reload the citizen's existing BOOKED appointment for that slot or specialty/day
        # Note: Do not touch citizen/slot attributes as they were expired on rollback
        reload_stmt = (
            select(HealthcareAppointment.ref_no)
            .where(
                HealthcareAppointment.citizen_id == citizen_id_val,
                HealthcareAppointment.status == "BOOKED",
                or_(
                    HealthcareAppointment.slot_id == slot_id_val,
                    and_(
                        HealthcareAppointment.specialty == slot_spec_val,
                        HealthcareAppointment.ist_date == slot_ist_date,
                    ),
                ),
            )
            .order_by(HealthcareAppointment.id.desc())
        )
        existing_ref = (await db.execute(reload_stmt)).scalars().first() or "UNKNOWN"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_APPOINTMENT",
                "message": f"You already have a booked appointment for {slot_spec_val} on {slot_ist_date}",
                "ref_no": existing_ref,
                "existing_ref_no": existing_ref,
            },
        ) from exc

    res_app = await db.execute(
        select(HealthcareAppointment)
        .where(HealthcareAppointment.id == appointment.id)
        .options(
            selectinload(HealthcareAppointment.facility),
            selectinload(HealthcareAppointment.slot),
        )
    )
    return res_app.scalar_one(), True, scheme_status


async def cancel_appointment(
    db: AsyncSession,
    citizen_id: int,
    ref_no: str,
    actor: str = "citizen",
) -> HealthcareAppointment:
    """Cancel a booked appointment: own and BOOKED only, at least 2 hours before the slot."""
    clean_ref = ref_no.strip()
    stmt = (
        select(HealthcareAppointment)
        .where(HealthcareAppointment.ref_no == clean_ref)
        .options(
            selectinload(HealthcareAppointment.facility),
            selectinload(HealthcareAppointment.slot),
        )
    )
    app = (await db.execute(stmt)).scalar_one_or_none()

    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment with reference '{clean_ref}' not found",
        )

    # Own citizen only: 404 for others to avoid leaking existence
    if app.citizen_id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment with reference '{clean_ref}' not found",
        )

    if app.status != "BOOKED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Appointment is not in BOOKED status (current status: {app.status})",
        )

    now_utc = datetime.now(timezone.utc)
    slot_utc = app.slot_time if app.slot_time.tzinfo else app.slot_time.replace(tzinfo=timezone.utc)

    # Reject if less than 2 hours before slot
    if slot_utc - now_utc < timedelta(hours=2):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appointments can only be cancelled at least 2 hours before the scheduled slot time",
        )

    # Conditional UPDATE to CANCELLED
    upd_app_stmt = (
        update(HealthcareAppointment)
        .where(
            HealthcareAppointment.id == app.id,
            HealthcareAppointment.status == "BOOKED",
        )
        .values(
            status="CANCELLED",
            cancelled_at=now_utc,
        )
    )
    res_upd = await db.execute(upd_app_stmt)
    if res_upd.rowcount == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Appointment is already cancelled",
        )

    # Conditional decrement booked capacity (never below 0)
    if app.slot_id:
        upd_slot_stmt = (
            update(HealthcareSlot)
            .where(
                HealthcareSlot.id == app.slot_id,
                HealthcareSlot.booked > 0,
            )
            .values(booked=HealthcareSlot.booked - 1)
        )
        await db.execute(upd_slot_stmt)

    # Record event and notification
    event = AppointmentEvent(
        appointment_id=app.id,
        action="CANCELLED",
        actor=actor,
        details={"ref_no": clean_ref, "actor": actor},
    )
    db.add(event)

    notif = Notification(
        citizen_id=citizen_id,
        type="APPOINTMENT_CANCELLED",
        message=f"Appointment {clean_ref} has been cancelled successfully.",
    )
    db.add(notif)

    await db.commit()
    res_canc = await db.execute(
        select(HealthcareAppointment)
        .where(HealthcareAppointment.id == app.id)
        .options(
            selectinload(HealthcareAppointment.facility),
            selectinload(HealthcareAppointment.slot),
        )
    )
    return res_canc.scalar_one()
