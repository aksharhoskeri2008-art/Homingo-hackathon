from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

FacilityType = Literal["PHC", "CHC", "CLINIC"]
AppointmentStatus = Literal["BOOKED", "CANCELLED"]


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    facility_type: FacilityType
    pincode: str
    specialties: list[str] = Field(default_factory=list)
    slots_available: int


class AppointmentCreate(BaseModel):
    citizen_id: int
    facility_id: int
    specialty: str
    slot_time: datetime
    health_scheme_applied: Optional[str] = None


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ref_no: str
    citizen_id: int
    facility_id: int
    specialty: str
    slot_time: datetime
    health_scheme_applied: Optional[str] = None
    status: AppointmentStatus
    created_at: datetime
