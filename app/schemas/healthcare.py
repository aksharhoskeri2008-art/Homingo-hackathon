from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

FacilityType = Literal["PHC", "CHC", "CLINIC"]
AppointmentStatus = Literal["BOOKED", "CANCELLED"]

KNOWN_SPECIALTIES = [
    "general_medicine",
    "pediatrics",
    "gynecology",
    "dental",
    "eye",
]


class SlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    specialty: str
    slot_time: datetime
    slot_time_ist: str
    capacity: int
    booked: int
    available_capacity: int


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    facility_type: FacilityType
    pincode: str
    specialties: list[str] = Field(default_factory=list)
    slots_available: int
    next_available_slots: list[SlotOut] = Field(default_factory=list)


class AppointmentCreate(BaseModel):
    citizen_id: int
    slot_id: int
    specialty: Optional[str] = None
    facility_id: Optional[int] = None
    health_scheme_applied: Optional[str] = Field(
        None,
        description="Client-supplied scheme is ignored; evaluated securely from verified vault.",
    )


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique appointment ID", examples=[7])
    ref_no: str = Field(..., description="Unique appointment reference number", examples=["APT-20261127-8K2L"])
    citizen_id: int = Field(..., description="Citizen ID", examples=[1])
    facility_id: int = Field(..., description="Healthcare facility ID", examples=[2])
    facility_name: Optional[str] = Field(None, description="Name of healthcare facility", examples=["Indiranagar Community Health Centre"])
    slot_id: Optional[int] = Field(None, description="Booked slot ID", examples=[15])
    specialty: str = Field(..., description="Medical specialty", examples=["general_medicine"])
    slot_time: datetime = Field(..., description="Slot time in UTC ISO 8601", examples=["2026-11-27T04:00:00Z"])
    slot_time_ist: Optional[str] = Field(None, description="Formatted display time in Asia/Kolkata timezone", examples=["2026-11-27 09:30 AM IST"])
    health_scheme_applied: Optional[str] = Field(None, description="Applied health scheme if verified and eligible", examples=["AYUSHMAN_LITE"])
    scheme_status: Optional[str] = Field(None, description="Health scheme eligibility evaluation status", examples=["AUTO_APPROVED"])
    status: AppointmentStatus = Field(..., description="Appointment status: BOOKED or CANCELLED", examples=["BOOKED"])
    cancelled_at: Optional[datetime] = Field(None, description="Cancellation timestamp if cancelled", examples=[None])
    created_at: datetime = Field(..., description="Booking creation timestamp", examples=["2026-11-26T04:10:00Z"])


class AppointmentCancelOut(BaseModel):
    ref_no: str
    status: AppointmentStatus
    cancelled_at: datetime
    message: str


class AppointmentListPage(BaseModel):
    items: list[AppointmentOut]
    total: int
    limit: int
    offset: int
