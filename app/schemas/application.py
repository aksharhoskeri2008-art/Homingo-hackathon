from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.citizen import OfficerDocumentOut

ApplicationDomain = Literal["welfare", "scholarship", "shop"]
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

    rule_name: str
    passed: bool
    details: Any = None
    recommendation: Optional[ApplicationStatus] = None
    status: Optional[str] = None
    missing_docs: list[str] = Field(default_factory=list)
    passed_rules: list[str] = Field(default_factory=list)
    failed_rules: list[str] = Field(default_factory=list)
    ignored_inputs: list[str] = Field(default_factory=list)


class ApplicationCreate(BaseModel):
    citizen_id: int
    domain: ApplicationDomain
    scheme_code: str
    form_data: dict[str, Any] = Field(default_factory=dict)
    vault_doc_ids: list[int] = Field(default_factory=list)


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    actor: str
    action: str
    details: dict[str, Any]
    created_at: datetime


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ref_no: str
    citizen_id: int
    domain: ApplicationDomain
    scheme_code: str
    form_data: dict[str, Any]
    rule_report: dict[str, Any]
    vault_doc_ids: list[int]
    status: ApplicationStatus
    idempotency_key: Optional[str] = None
    decided_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    audit_logs: list[AuditLogOut] = Field(default_factory=list)


class CitizenApplicationListPage(BaseModel):
    items: list[ApplicationOut]
    total: int
    limit: int
    offset: int


class OfficerApplicationDetail(ApplicationOut):
    documents: list[OfficerDocumentOut] = Field(default_factory=list)
    channel: Optional[str] = None
    transcript_snippet: Optional[str] = None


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
    remarks: Optional[str] = None
    officer_id: Optional[str] = "officer"


class OfficerRequestDocsIn(BaseModel):
    doc_types: list[str]
    message: str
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


class OfficerDecisionIn(BaseModel):
    action: OfficerAction
    remarks: Optional[str] = None
    officer_id: Optional[str] = "officer"

    @property
    def normalized_status(self) -> ApplicationStatus:
        if self.action in ("APPROVE", "APPROVED"):
            return "APPROVED"
        elif self.action in ("REJECT", "REJECTED"):
            return "REJECTED"
        elif self.action in ("MISSING_DOCS", "REQUEST_DOCS"):
            return "MISSING_DOCS"
        elif self.action in ("OFFICER_REVIEW", "REOPEN"):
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
