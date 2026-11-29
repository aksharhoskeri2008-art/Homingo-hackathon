from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.citizen import OfficerDocumentOut

ApplicationDomain = Literal["welfare", "scholarship", "shop", "health"]
ApplicationStatus = Literal[
    "AUTO_APPROVED",
    "OFFICER_REVIEW",
    "APPROVED",
    "REJECTED",
    "MISSING_DOCS",
]
OfficerAction = Literal[
    "APPROVE", "REJECT", "APPROVED", "REJECTED",
    "MISSING_DOCS", "REQUEST_DOCS", "OFFICER_REVIEW", "REOPEN",
]


class EligibilityRequest(BaseModel):
    citizen_id: int
    domain: ApplicationDomain
    scheme_code: str
    form_data: dict[str, Any] = Field(default_factory=dict)


class SchemeCheckRequest(BaseModel):
    citizen_id: int
    scheme_code: str
    extra_inputs: dict[str, Any] = Field(default_factory=dict)


class RuleCheckResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule_name: str = Field(..., description="Target scheme code evaluated", examples=["RATION_BPL"])
    passed: bool = Field(..., description="Whether all criteria passed for auto approval", examples=[True])
    details: Any = Field(None, description="Detailed evaluation report breakdown", examples=[{"status": "AUTO_APPROVED", "explanation": "All criteria met"}])
    recommendation: Optional[str] = Field(None, description="Rule recommendation (AUTO_APPROVED, OFFICER_REVIEW, MISSING_DOCS, REJECTED)", examples=["AUTO_APPROVED"])
    status: Optional[str] = Field(None, description="Evaluation outcome status", examples=["AUTO_APPROVED"])
    missing_docs: list[str] = Field(default_factory=list, description="Missing required document types", examples=[[]])
    missing_inputs: list[str] = Field(default_factory=list, description="Missing self-declared input fields", examples=[[]])
    passed_rules: list[str] = Field(default_factory=list, description="Descriptions of criteria that passed", examples=[["annual_income <= 150000"]])
    failed_rules: list[str] = Field(default_factory=list, description="Descriptions of criteria that failed", examples=[[]])
    ignored_inputs: list[str] = Field(default_factory=list, description="Inputs overridden by verified vault", examples=[[]])
    self_declared_fields: list[str] = Field(default_factory=list, description="Self-declared criteria fields requiring officer review", examples=[[]])


class ApplicationCreate(BaseModel):
    citizen_id: int = Field(..., description="Applicant citizen ID", examples=[1])
    domain: ApplicationDomain = Field(..., description="Scheme domain (welfare, scholarship, shop, health)", examples=["welfare"])
    scheme_code: str = Field(..., description="Scheme identifier code", examples=["RATION_BPL"])
    form_data: dict[str, Any] = Field(default_factory=dict, description="Self-declared input values", examples=[{}])
    vault_doc_ids: list[int] = Field(default_factory=list, description="Attached vault document IDs", examples=[[101, 102]])

    @field_validator("form_data")
    @classmethod
    def validate_form_data(cls, v: dict[str, Any]) -> dict[str, Any]:
        if len(v) > 20:
            raise ValueError("form_data exceeds maximum allowed keys (max 20)")
        return v


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Audit log ID", examples=[1])
    application_id: int = Field(..., description="Associated application ID", examples=[42])
    actor: str = Field(..., description="Actor who performed the action", examples=["system"])
    action: str = Field(..., description="Action name (SUBMITTED, AUTO_APPROVED, OFFICER_DECISION)", examples=["AUTO_APPROVED"])
    details: dict[str, Any] = Field(default_factory=dict, description="Action context details")
    created_at: datetime = Field(..., description="Action timestamp", examples=["2026-11-26T04:05:00Z"])


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique application ID", examples=[42])
    ref_no: str = Field(..., description="Unique application reference number", examples=["APP-20261126-RATION_BPL-1A2B"])
    citizen_id: int = Field(..., description="Applicant citizen ID", examples=[1])
    domain: ApplicationDomain = Field(..., description="Domain classification", examples=["welfare"])
    scheme_code: str = Field(..., description="Scheme code applied for", examples=["RATION_BPL"])
    form_data: dict[str, Any] = Field(..., description="Self-declared form inputs", examples=[{}])
    rule_report: dict[str, Any] = Field(..., description="Rule engine evaluation report", examples=[{"status": "AUTO_APPROVED", "explanation": "All criteria met"}])
    vault_doc_ids: list[int] = Field(..., description="Vault document IDs attached to application", examples=[[101, 102]])
    status: ApplicationStatus = Field(..., description="Current application lifecycle status", examples=["AUTO_APPROVED"])
    idempotency_key: Optional[str] = Field(None, description="Client-supplied idempotency key", examples=["my-idempotency-key-01"])
    decided_at: Optional[datetime] = Field(None, description="Timestamp when decision was made", examples=["2026-11-26T04:05:00Z"])
    created_at: datetime = Field(..., description="Application submission timestamp", examples=["2026-11-26T04:05:00Z"])
    updated_at: datetime = Field(..., description="Last update timestamp", examples=["2026-11-26T04:05:00Z"])
    audit_logs: list[AuditLogOut] = Field(default_factory=list, description="Immutable audit trail of actions")


class CitizenApplicationListPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    limit: int
    offset: int


class OfficerApplicationDetail(ApplicationOut):
    documents: list[OfficerDocumentOut] = Field(default_factory=list)
    channel: Optional[str] = None
    transcript_snippet: Optional[str] = None
    self_declared_criteria: list[dict[str, Any]] = Field(default_factory=list)
    document_verified_criteria: list[dict[str, Any]] = Field(default_factory=list)


class OfficerQueueResponse(BaseModel):
    items: list[OfficerQueueItem]
    total: int
    limit: int
    offset: int


class OfficerDocumentListPage(BaseModel):
    items: list[OfficerDocumentOut]
    total: int
    limit: int
    offset: int


class OfficerDocumentDecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    remarks: Optional[str] = Field(None, max_length=500, description="Officer verification remarks")
    officer_id: Optional[str] = "officer"


class OfficerRequestDocsIn(BaseModel):
    doc_types: list[str]
    message: str = Field(..., max_length=500, description="Notification message to citizen")
    officer_id: Optional[str] = "officer"


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    citizen_id: int
    type: str
    message: str
    created_at: datetime
    read_at: Optional[datetime] = None


class CitizenNotificationListPage(BaseModel):
    items: list[NotificationOut]
    total: int
    unread_count: int
    limit: int = 20
    offset: int = 0


class OfficerApplicationListPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    limit: int
    offset: int


class OfficerDecisionIn(BaseModel):
    action: Optional[OfficerAction] = None
    decision: Optional[str] = None
    remarks: Optional[str] = Field(None, max_length=500, description="Officer approval/rejection remarks")
    officer_id: Optional[str] = "officer"

    def model_post_init(self, __context: Any) -> None:
        if not self.action and self.decision:
            dec_upper = str(self.decision).upper()
            if dec_upper in ("APPROVE", "REJECT", "APPROVED", "REJECTED", "MISSING_DOCS", "OFFICER_REVIEW"):
                self.action = dec_upper  # type: ignore[assignment]
        if not self.action:
            self.action = "REJECT"

    @property
    def normalized_status(self) -> ApplicationStatus:
        act = (self.action or (self.decision.upper() if self.decision else "REJECT")).upper()
        if act in ("APPROVE", "APPROVED"):
            return "APPROVED"
        elif act in ("REJECT", "REJECTED"):
            return "REJECTED"
        elif act in ("MISSING_DOCS", "REQUEST_DOCS"):
            return "MISSING_DOCS"
        elif act in ("OFFICER_REVIEW", "REOPEN"):
            return "OFFICER_REVIEW"
        return "REJECTED"


class OfficerQueueItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ref_no: str
    citizen_id: int
    domain: ApplicationDomain
    scheme_code: str
    status: ApplicationStatus
    created_at: datetime
    summary: str
    passed_checks: list[str] = Field(default_factory=list)
    failed_checks: list[str] = Field(default_factory=list)
    missing_docs: list[str] = Field(default_factory=list)


class OfficerStatsOut(BaseModel):
    total_applications: int
    status_counts: dict[str, int]
    percent_auto_approved: float
    avg_processing_time_seconds: float
    auto_approved_avg_seconds: float = 0.0
    appointment_counts: dict[str, int] = Field(
        default_factory=lambda: {"total": 0, "BOOKED": 0, "CANCELLED": 0}
    )


OFFICER_NAME_REGEX = re.compile(r"^[A-Za-z0-9 .'-]{2,40}$")


class OfficerLoginRequest(BaseModel):
    name: str = Field(..., description="Officer name / identifier", examples=["Officer K. Raman"])
    password: str = Field(..., min_length=1, max_length=200, description="Officer password", examples=["securepassword123"])

    @field_validator("name", mode="before")
    @classmethod
    def validate_and_clean_name(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("Officer name must be a string")
        # Trim leading and trailing whitespace
        trimmed = v.strip()
        # Collapse internal multiple spaces
        collapsed = re.sub(r"\s+", " ", trimmed)
        # Check no colon explicitly
        if ":" in collapsed:
            raise ValueError("Officer name cannot contain colons (':')")
        if not OFFICER_NAME_REGEX.fullmatch(collapsed):
            raise ValueError(
                "Officer name must be 2 to 40 characters and contain only letters, digits, spaces, dots, apostrophes, and hyphens"
            )
        return collapsed


class OfficerLoginResponse(BaseModel):
    token: str = Field(..., description="HMAC-signed officer bearer token")
    expires_at: str = Field(..., description="ISO 8601 expiry timestamp")
    officer: str = Field(..., description="Officer name")
