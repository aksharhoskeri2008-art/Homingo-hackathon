from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Citizen(Base):
    __tablename__ = "citizens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    pincode: Mapped[str] = mapped_column(String(10), nullable=False)
    preferred_lang: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    documents: Mapped[list[VerifiedDocument]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    applications: Mapped[list[Application]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    appointments: Mapped[list[HealthcareAppointment]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    consent_records: Mapped[list[ConsentRecord]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    assist_sessions: Mapped[list[AssistSession]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    notifications: Mapped[list[Notification]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )
    call_sessions: Mapped[list[CallSession]] = relationship(
        back_populates="citizen",
        cascade="all, delete-orphan",
    )


class VerifiedDocument(Base):
    __tablename__ = "verified_documents"
    __table_args__ = (
        Index(
            "uq_citizen_doc_type_current",
            "citizen_id",
            "doc_type",
            unique=True,
            sqlite_where=text("is_current = 1"),
            postgresql_where=text("is_current = true"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # aadhaar | income | caste | domicile | marksheet | shop_lease
    doc_type: Mapped[str] = mapped_column(String(50), nullable=False)
    doc_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    # VERIFIED | PENDING | REJECTED | NEEDS_REVIEW | SUPERSEDED
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    source: Mapped[str] = mapped_column(String(20), default="live", nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    internal_flags: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="documents")
    document_audits: Mapped[list[DocumentAudit]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index(
            "uq_citizen_idempotency_key",
            "citizen_id",
            "idempotency_key",
            unique=True,
            sqlite_where=text("idempotency_key IS NOT NULL"),
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ref_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # welfare | scholarship | shop
    domain: Mapped[str] = mapped_column(String(50), nullable=False)
    scheme_code: Mapped[str] = mapped_column(String(50), nullable=False)
    form_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    rule_report: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    vault_doc_ids: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # AUTO_APPROVED | OFFICER_REVIEW | APPROVED | REJECTED | MISSING_DOCS
    status: Mapped[str] = mapped_column(String(30), default="OFFICER_REVIEW", nullable=False)
    decided_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="applications")
    audit_logs: Mapped[list[AuditLog]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
    )


class HealthcareFacility(Base):
    __tablename__ = "healthcare_facilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # PHC | CHC | CLINIC
    facility_type: Mapped[str] = mapped_column(String(20), nullable=False)
    pincode: Mapped[str] = mapped_column(String(10), index=True, nullable=False)
    specialties: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    slots_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    appointments: Mapped[list[HealthcareAppointment]] = relationship(
        back_populates="facility",
        cascade="all, delete-orphan",
    )


class HealthcareAppointment(Base):
    __tablename__ = "healthcare_appointments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ref_no: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("healthcare_facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    specialty: Mapped[str] = mapped_column(String(100), nullable=False)
    slot_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    health_scheme_applied: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    # BOOKED | CANCELLED
    status: Mapped[str] = mapped_column(String(20), default="BOOKED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="appointments")
    facility: Mapped[HealthcareFacility] = relationship(back_populates="appointments")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    application: Mapped[Application] = relationship(back_populates="audit_logs")


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    purpose: Mapped[str] = mapped_column(String(100), nullable=False)
    evidence: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="consent_records")


class AssistSession(Base):
    __tablename__ = "assist_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    pending_confirmation: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    last_scheme_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="assist_sessions")


class DocumentAudit(Base):
    __tablename__ = "document_audits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    doc_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("verified_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    officer_id: Mapped[str] = mapped_column(String(100), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    remarks: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    document: Mapped[VerifiedDocument] = relationship(back_populates="document_audits")


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    citizen: Mapped[Citizen] = relationship(back_populates="notifications")


class CallSession(Base):
    __tablename__ = "call_sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    citizen_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("citizens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # chat | voice
    channel: Mapped[str] = mapped_column(String(20), nullable=False)
    lang: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    # ACTIVE | ENDED
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    # client | disconnect | idle | superseded | error
    end_reason: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    latency_stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    summary: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # NONE | PENDING | DONE | FAILED
    summary_status: Mapped[str] = mapped_column(String(20), default="NONE", nullable=False)
    # NONE | PENDING | DELIVERED | FAILED
    webhook_status: Mapped[str] = mapped_column(String(20), default="NONE", nullable=False)

    citizen: Mapped[Citizen] = relationship(back_populates="call_sessions")
    turns: Mapped[list[CallTurn]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="CallTurn.ts",
    )


class CallTurn(Base):
    __tablename__ = "call_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("call_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # user | assistant | system
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    # MASKED text
    text: Mapped[str] = mapped_column(String(4000), nullable=False)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    application_ref: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    # assist | voice_http | voice_ws | system_event
    source: Mapped[str] = mapped_column(String(30), nullable=False)

    session: Mapped[CallSession] = relationship(back_populates="turns")


