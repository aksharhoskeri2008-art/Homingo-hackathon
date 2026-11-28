from typing import Optional
from pydantic import BaseModel, Field


class MidCallDocResult(BaseModel):
    id: int = Field(..., description="Stored document ID in vault", examples=[101])
    doc_type: str = Field(..., description="Canonical document type", examples=["income"])
    status: str = Field(..., description="Document verification status (VERIFIED, NEEDS_REVIEW, REJECTED)", examples=["VERIFIED"])
    confidence: Optional[float] = Field(None, description="OCR extraction confidence score (0.0 to 1.0)", examples=[0.95])
    warnings: list[str] = Field(default_factory=list, description="Any warnings identified during verification", examples=[[]])


class MidCallEligibilitySnapshot(BaseModel):
    scheme_code: Optional[str] = Field(None, description="Target scheme code being evaluated", examples=["RATION_BPL"])
    scheme_name: Optional[str] = Field(None, description="Human-readable scheme name", examples=["Ration BPL Card Scheme"])
    status: Optional[str] = Field(None, description="Eligibility evaluation status", examples=["AUTO_APPROVED"])
    is_eligible: bool = Field(False, description="Whether all criteria are satisfied for auto-approval", examples=[True])
    missing_docs: list[str] = Field(default_factory=list, description="List of required document types still missing", examples=[[]])


class MidCallDocUploadResponse(BaseModel):
    verification_result: MidCallDocResult = Field(..., description="Result of document verification")
    eligibility_snapshot: MidCallEligibilitySnapshot = Field(..., description="Immediate scheme eligibility recheck snapshot")
    message: str = Field(..., description="Spoken feedback message queued for voice session", examples=["Your Income Certificate has been verified. You are now eligible for Ration BPL."])
    pushed_to_voice: bool = Field(..., description="Whether the spoken message was pushed to an active WebSocket connection", examples=[True])
