from typing import Optional
from pydantic import BaseModel, Field


class AssistRequest(BaseModel):
    citizen_id: int = Field(..., description="Target citizen ID", examples=[1])
    message: str = Field(..., min_length=1, max_length=1000, description="Citizen input message/query", examples=["Apply for ration card"])
    lang: Optional[str] = Field(None, description="Preferred language code (e.g. en, hi, kn)", examples=["kn"])
    session_id: Optional[str] = Field(None, description="Optional conversational session ID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])


class AssistResponse(BaseModel):
    reply: str = Field(
        ...,
        description="Assistant response ending with next step",
        examples=["You are eligible for the Ration BPL Card scheme. Would you like to confirm submission?\n\nNext step: Reply YES to confirm."],
    )
    suggested_actions: list[str] = Field(
        default_factory=list,
        description="Follow-up suggested quick actions",
        examples=[["YES, confirm application", "No, cancel"]],
    )
    application_ref: Optional[str] = Field(None, description="Application reference if submitted", examples=[None])
    session_id: str = Field(..., description="Active session ID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])
    mode: str = Field(default="fallback", description="Processing mode: live or fallback", examples=["fallback"])


class VoiceTurnResponse(BaseModel):
    transcript: str = Field(..., description="Recognized speech transcript", examples=["apply for ration card"])
    reply_text: str = Field(..., description="Assistant text response", examples=["You are eligible for the Ration BPL Card scheme. Would you like to submit your application?\n\nNext step: Reply YES to submit."])
    audio_base64: str = Field(..., description="Synthesized TTS speech audio in base64", examples=["UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA="])
    suggested_actions: list[str] = Field(default_factory=list, description="Follow-up suggested quick actions", examples=[["YES", "NO"]])
    application_ref: Optional[str] = Field(None, description="Application reference if submitted", examples=[None])
    session_id: str = Field(..., description="Active session ID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])
    audio_format: str = Field(default="wav", description="Audio format (e.g. wav, mp3)", examples=["wav"])
    audio_chunks: Optional[list[str]] = Field(None, description="Audio chunks if non-wav multi-chunk TTS", examples=[["UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA="]])
    error_code: Optional[str] = Field(None, description="Error code if STT or processing failed", examples=[None])
    tts_error: Optional[str] = Field(None, description="TTS error code if synthesis failed", examples=[None])
