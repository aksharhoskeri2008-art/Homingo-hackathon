from pydantic import BaseModel, Field


class DemoResetResponse(BaseModel):
    status: str = Field(..., description="Operation status", examples=["ok"])
    message: str = Field(..., description="Confirmation message", examples=["Demo database successfully reset and reseeded."])


class PersonaOut(BaseModel):
    key: str = Field(..., description="Unique persona identifier key", examples=["auto_approved"])
    name: str = Field(..., description="Persona citizen full name", examples=["Aarav Gowda"])
    phone: str = Field(..., description="Persona telephone number", examples=["9876543210"])
    outcome: str = Field(..., description="Expected system outcome", examples=["Auto-Approved"])
    scheme: str = Field(..., description="Primary scheme tested", examples=["RATION_BPL"])
    description: str = Field(..., description="Persona profile summary", examples=["Has verified Aadhaar & Income (Rs 1.2L). Meets all BPL criteria."])
    expected_status: str = Field(..., description="Expected application or eligibility status", examples=["AUTO_APPROVED"])
