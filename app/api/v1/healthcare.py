from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Citizen, HealthcareAppointment
from app.schemas.error import make_error_responses
from app.schemas.healthcare import (
    KNOWN_SPECIALTIES,
    AppointmentCancelOut,
    AppointmentCreate,
    AppointmentListPage,
    AppointmentOut,
    FacilityOut,
    SlotOut,
)
from app.services.healthcare_service import (
    _appointment_to_schema,
    book_appointment,
    cancel_appointment,
    list_slots,
    search_facilities,
)

router = APIRouter(prefix="/api/v1/healthcare", tags=["healthcare"])
_PINCODE_REGEX = re.compile(r"^\d{6}$")


@router.get(
    "/facilities",
    response_model=list[FacilityOut],
    summary="Search nearby healthcare facilities and slot availability",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 422, 429),
)
async def get_healthcare_facilities(
    pincode: Optional[str] = Query(None, description="6-digit postal pincode"),
    specialty: Optional[str] = Query(None, description="Medical specialty"),
    limit: int = Query(10, ge=1, le=10, description="Max results"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> list[FacilityOut]:
    """Search healthcare facilities with proximity ordering and next available slots."""
    if pincode and not _PINCODE_REGEX.match(pincode.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid pincode '{pincode}'. Pincode must be exactly 6 digits.",
        )
    if specialty and specialty.strip().lower() not in KNOWN_SPECIALTIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid specialty '{specialty}'. Allowed: {KNOWN_SPECIALTIES}",
        )
    return await search_facilities(db=db, pincode=pincode, specialty=specialty, limit=limit)


@router.get(
    "/facilities/{id}/slots",
    response_model=list[SlotOut],
    summary="List available appointment slots for a facility",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 404, 422, 429),
)
async def get_facility_slots(
    id: int,
    specialty: Optional[str] = Query(None, description="Medical specialty"),
    date: Optional[str] = Query(None, description="Date in YYYY-MM-DD format (Asia/Kolkata)"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> list[SlotOut]:
    """List available future appointment slots for a facility."""
    if specialty and specialty.strip().lower() not in KNOWN_SPECIALTIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid specialty '{specialty}'. Allowed: {KNOWN_SPECIALTIES}",
        )
    if date:
        try:
            datetime.strptime(date.strip(), "%Y-%m-%d")
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid date format '{date}'. Expected YYYY-MM-DD.",
            ) from exc
    return await list_slots(db=db, facility_id=id, specialty=specialty, date_str=date)


@router.post(
    "/appointments",
    response_model=AppointmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Book a healthcare appointment",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("apt_booking", 10, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 409, 422, 429),
)
async def create_appointment_endpoint(
    payload: AppointmentCreate,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> AppointmentOut:
    """Book a healthcare appointment. Citizen token required and citizen_id must match."""
    if current_citizen.id != payload.citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only book appointments for your own citizen profile",
        )
    if idempotency_key is not None and len(idempotency_key) > 64:
        raise HTTPException(
            status_code=422,
            detail="Idempotency-Key must not exceed 64 characters",
        )
    clean_spec = payload.specialty.strip().lower() if payload.specialty else None
    if clean_spec is not None and clean_spec not in KNOWN_SPECIALTIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid specialty '{payload.specialty}'. Allowed: {KNOWN_SPECIALTIES}",
        )

    appointment, is_new, scheme_status = await book_appointment(
        db=db,
        citizen=current_citizen,
        slot_id=payload.slot_id,
        specialty=clean_spec,
        channel="api",
        idempotency_key=idempotency_key,
    )
    return _appointment_to_schema(appointment, scheme_status=scheme_status)


@router.get(
    "/appointments",
    response_model=AppointmentListPage,
    summary="List authenticated citizen's booked appointments",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 422, 429),
)
async def list_citizen_appointments(
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> AppointmentListPage:
    """List citizen's own appointments paginated, newest first."""
    count_stmt = (
        select(func.count())
        .select_from(HealthcareAppointment)
        .where(HealthcareAppointment.citizen_id == current_citizen.id)
    )
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = (
        select(HealthcareAppointment)
        .where(HealthcareAppointment.citizen_id == current_citizen.id)
        .options(selectinload(HealthcareAppointment.facility))
        .order_by(HealthcareAppointment.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    apps = (await db.execute(stmt)).scalars().all()

    items = [_appointment_to_schema(a) for a in apps]
    return AppointmentListPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/appointments/{ref_no}",
    response_model=AppointmentOut,
    summary="Get healthcare appointment details by reference number",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 404, 429),
)
async def get_appointment_detail(
    ref_no: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> AppointmentOut:
    """Get appointment detail. Own only; returns 404 for other citizens."""
    stmt = (
        select(HealthcareAppointment)
        .where(HealthcareAppointment.ref_no == ref_no.strip())
        .options(selectinload(HealthcareAppointment.facility))
    )
    app = (await db.execute(stmt)).scalar_one_or_none()

    if app is None or app.citizen_id != current_citizen.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Appointment with reference '{ref_no}' not found",
        )

    return _appointment_to_schema(app)


@router.post(
    "/appointments/{ref_no}/cancel",
    response_model=AppointmentCancelOut,
    summary="Cancel a booked healthcare appointment",
    tags=["healthcare"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 404, 409, 429),
)
async def cancel_appointment_endpoint(
    ref_no: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> AppointmentCancelOut:
    """Cancel a booked appointment (own only, >= 2 hours before slot)."""
    app = await cancel_appointment(
        db=db,
        citizen_id=current_citizen.id,
        ref_no=ref_no,
        actor="citizen",
    )
    canc_time = app.cancelled_at or datetime.now(timezone.utc)
    return AppointmentCancelOut(
        ref_no=app.ref_no,
        status=app.status,  # type: ignore[arg-type]
        cancelled_at=canc_time,
        message=f"Appointment {app.ref_no} has been cancelled successfully.",
    )
