from typing import Any, Literal, Optional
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


class VoiceConverseAction(BaseModel):
    type: Literal["navigate", "fill_form", "check_eligibility", "none"] = Field(
        "none",
        description="UI action for the frontend to execute",
    )
    route: str = Field("/", description="Target portal route for navigation or form action")
    fields: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured form field values to populate on the target page",
    )


class VoiceConverseRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=2000, description="User voice or text transcript")
    language: str = Field("en-IN", description="BCP-47 language code: en-IN, kn-IN, or hi-IN")
    current_page: str = Field("/", description="Current frontend pathname, e.g. /, /schemes, /healthcare, /shop")
    session_id: Optional[str] = Field(None, max_length=128, description="Client conversation session ID")


class VoiceConverseResponse(BaseModel):
    reply_text: str = Field(..., description="Concise human-readable answer")
    spoken_text: str = Field(..., description="Short natural sentence optimized for TTS")
    language: str = Field(..., description="Normalized BCP-47 language code: en-IN, kn-IN, or hi-IN")
    intent: Literal["welfare", "healthcare", "shop_registration", "general"] = Field(
        ...,
        description="Classified user intent domain",
    )
    action: VoiceConverseAction = Field(..., description="Structured UI navigation/form action")
    suggested_prompts: list[str] = Field(default_factory=list, description="Follow-up prompt chips")
    transcript: Optional[str] = Field(None, description="Transcribed user speech when processed from audio")
    session_id: Optional[str] = Field(None, description="Conversation session ID")
