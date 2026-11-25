from typing import Optional
from pydantic import BaseModel, Field


class AssistRequest(BaseModel):
    citizen_id: int = Field(..., description="Target citizen ID")
    message: str = Field(..., min_length=1, description="Citizen input message/query")
    lang: Optional[str] = Field(None, description="Preferred language code (e.g. en, hi, kn)")
    session_id: Optional[str] = Field(None, description="Optional conversational session ID")


class AssistResponse(BaseModel):
    reply: str = Field(..., description="Assistant response ending with next step")
    suggested_actions: list[str] = Field(default_factory=list, description="Follow-up suggested quick actions")
    application_ref: Optional[str] = Field(None, description="Application reference if submitted")
    session_id: str = Field(..., description="Active session ID")
    mode: str = Field(default="fallback", description="Processing mode: live or fallback")


class VoiceTurnResponse(BaseModel):
    transcript: str = Field(..., description="Recognized speech transcript")
    reply_text: str = Field(..., description="Assistant text response")
    audio_base64: str = Field(..., description="Synthesized TTS speech audio in base64")
    suggested_actions: list[str] = Field(default_factory=list, description="Follow-up suggested quick actions")
    application_ref: Optional[str] = Field(None, description="Application reference if submitted")
    session_id: str = Field(..., description="Active session ID")
    audio_format: str = Field(default="wav", description="Audio format (e.g. wav, mp3)")
    audio_chunks: Optional[list[str]] = Field(None, description="Audio chunks if non-wav multi-chunk TTS")
    error_code: Optional[str] = Field(None, description="Error code if STT or processing failed")
    tts_error: Optional[str] = Field(None, description="TTS error code if synthesis failed")
