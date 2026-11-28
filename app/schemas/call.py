from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class CallTurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique turn ID", examples=[1])
    role: str = Field(..., description="Role of the speaker (user, assistant, system)", examples=["user"])
    text: str = Field(..., description="Redacted / PII-masked spoken or text content", examples=["Apply for ration card"])
    source: str = Field(..., description="Origin of this turn (voice_ws, voice_http, assist, system_event)", examples=["voice_ws"])
    tool_calls: Optional[list[Any]] = Field(None, description="Optional tool calls invoked during this turn", examples=[None])
    application_ref: Optional[str] = Field(None, description="Associated application reference if created in this turn", examples=[None])
    ts: datetime = Field(..., description="Timestamp of the turn (UTC ISO 8601)", examples=["2026-11-26T04:00:15Z"])


class CallSessionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str = Field(..., description="Unique call session UUID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])
    citizen_id: int = Field(..., description="ID of the authenticated citizen", examples=[1])
    channel: str = Field(..., description="Communication channel (voice, chat, voice_ws)", examples=["voice"])
    lang: str = Field(..., description="Language code used during the session", examples=["kn"])
    started_at: Optional[str] = Field(None, description="Session start timestamp", examples=["2026-11-26T04:00:00Z"])
    last_activity_at: Optional[str] = Field(None, description="Last activity timestamp", examples=["2026-11-26T04:05:00Z"])
    ended_at: Optional[str] = Field(None, description="Session termination timestamp", examples=["2026-11-26T04:05:30Z"])
    status: str = Field(..., description="Session status (ACTIVE, ENDED)", examples=["ENDED"])
    end_reason: Optional[str] = Field(None, description="Reason for call termination (completed, timeout, error)", examples=["completed"])
    turn_count: int = Field(0, description="Total number of conversation turns", examples=[6])
    summary: Optional[Any] = Field(
        None,
        description="LLM-generated post-call summary with PII masked or structured summary dict",
        examples=["Citizen called regarding Ration BPL eligibility. Application APP-20261126-RATION_BPL-1A2B submitted successfully."],
    )
    summary_status: Optional[str] = Field(None, description="Status of summary generation (PENDING, DONE, FAILED)", examples=["DONE"])
    webhook_status: Optional[str] = Field(None, description="Status of webhook delivery (PENDING, SUCCESS, FAILED)", examples=["SUCCESS"])


class CallSessionListPage(BaseModel):
    items: list[CallSessionItem] = Field(..., description="Paginated list of call sessions")
    total: int = Field(..., description="Total matching call sessions count", examples=[1])
    limit: int = Field(..., description="Items per page", examples=[20])
    offset: int = Field(..., description="Pagination offset", examples=[0])


class CallSessionDetail(BaseModel):
    id: str = Field(..., description="Unique call session UUID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])
    citizen_id: int = Field(..., description="ID of the authenticated citizen", examples=[1])
    channel: str = Field(..., description="Communication channel (voice, chat, voice_ws)", examples=["voice"])
    lang: str = Field(..., description="Language code used during the session", examples=["kn"])
    started_at: Optional[str] = Field(None, description="Session start timestamp", examples=["2026-11-26T04:00:00Z"])
    last_activity_at: Optional[str] = Field(None, description="Last activity timestamp", examples=["2026-11-26T04:05:00Z"])
    ended_at: Optional[str] = Field(None, description="Session termination timestamp", examples=["2026-11-26T04:05:30Z"])
    status: str = Field(..., description="Session status (ACTIVE, ENDED)", examples=["ENDED"])
    end_reason: Optional[str] = Field(None, description="Reason for call termination", examples=["completed"])
    turn_count: int = Field(0, description="Total number of conversation turns", examples=[6])
    latency_stats: Optional[dict[str, Any]] = Field(None, description="Aggregated latency metrics for speech and LLM processing", examples=[None])
    summary: Optional[Any] = Field(
        None,
        description="LLM-generated post-call summary with PII masked or structured summary dict",
        examples=["Citizen called regarding Ration BPL eligibility. Application submitted successfully."],
    )
    summary_status: Optional[str] = Field(None, description="Summary generation status", examples=["DONE"])
    webhook_status: Optional[str] = Field(None, description="Webhook delivery status", examples=["SUCCESS"])
    turns: list[CallTurnOut] = Field(default_factory=list, description="Ordered conversation turns with PII masked")


class CallEndResponse(BaseModel):
    id: str = Field(..., description="Unique call session UUID", examples=["7f8b8941-729f-4318-8742-5f65f12e8790"])
    status: str = Field(..., description="Call session status", examples=["ENDED"])
    ended_at: Optional[str] = Field(None, description="Session termination timestamp (UTC ISO 8601)", examples=["2026-11-26T04:05:30Z"])
    end_reason: Optional[str] = Field(None, description="Reason for call termination", examples=["client"])
    summary_status: Optional[str] = Field(None, description="Summary generation status", examples=["PENDING"])
