from datetime import datetime, timezone
import hmac
import logging
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.rate_limit import get_client_ip, global_rate_limiter, rate_limit
from app.core.security import generate_officer_token, require_officer_key
from app.db.session import get_db
from app.models.entities import (
    Application,
    AuditLog,
    CallSession,
    CallTurn,
    DocumentAudit,
    HealthcareAppointment,
    Notification,
    VerifiedDocument,
)
from app.schemas.application import (
    ApplicationOut,
    OfficerApplicationDetail,
    OfficerApplicationListPage,
    OfficerDecisionIn,
    OfficerDocumentDecisionIn,
    OfficerDocumentListPage,
    OfficerLoginRequest,
    OfficerLoginResponse,
    OfficerQueueItem,
    OfficerQueueResponse,
    OfficerRequestDocsIn,
    OfficerStatsOut,
)
from app.schemas.call import CallSessionDetail, CallSessionListPage
from app.core.timezone import get_kolkata_tz
from app.schemas.citizen import OfficerDocumentOut
from app.schemas.error import make_error_responses
from app.schemas.healthcare import AppointmentListPage
from app.schemas.vault_fields import CANONICAL_DOC_SCHEMAS
from app.services.healthcare_service import _appointment_to_schema
from app.services.rule_engine import evaluate_eligibility
from app.services.vault_service import get_citizen_vault

logger = logging.getLogger(__name__)

auth_router = APIRouter(
    prefix="/api/v1/officer",
    tags=["officer"],
)


@auth_router.post(
    "/login",
    response_model=OfficerLoginResponse,
    summary="Authenticate officer session using name and password",
    tags=["officer"],
    responses=make_error_responses(400, 401, 422, 429),
)
async def officer_login(
    request: Request,
    payload: OfficerLoginRequest,
) -> OfficerLoginResponse:
    """Authenticate government officer using name and password.

    Never exposes the static officer key. Returns HMAC bearer token with role claim.
    """
    settings = get_settings()
    client_ip = get_client_ip(request, trust_proxy=settings.TRUST_PROXY)
    request_id = getattr(request.state, "request_id", None) or request.headers.get("x-request-id", "unknown")

    # 1. Check if officer login is globally in cooldown (20 failures in 10m locks for 2m)
    remaining_global = global_rate_limiter.check_officer_global_cooldown()
    if remaining_global is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Officer login is temporarily in cool-down due to excessive failed attempts. Please retry after {remaining_global} seconds.",
            headers={"Retry-After": str(remaining_global)},
        )

    # 2. Check if client IP is currently locked out (5 failures per IP in 10m locks for 5m)
    remaining_ip = global_rate_limiter.check_officer_ip_lockout(client_ip)
    if remaining_ip is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts from this IP. Please retry after {remaining_ip} seconds.",
            headers={"Retry-After": str(remaining_ip)},
        )

    # 3. Constant-time comparison for password verification
    # Timing protection: Always execute hmac.compare_digest against OFFICER_PASSWORD to ensure
    # execution duration does not differ between unknown-name and incorrect-password cases.
    is_valid_pwd = hmac.compare_digest(payload.password, settings.OFFICER_PASSWORD)

    if not is_valid_pwd:
        ip_lock, global_lock = global_rate_limiter.record_failed_officer_login(client_ip)
        # Log failure with IP and request ID, but NEVER the submitted password
        logger.warning(
            "Failed officer login attempt: ip='%s', request_id='%s', name='%s'",
            client_ip,
            request_id,
            payload.name,
        )
        if global_lock is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Officer login is temporarily in cool-down due to excessive failed attempts. Please retry after {global_lock} seconds.",
                headers={"Retry-After": str(global_lock)},
            )
        if ip_lock is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts from this IP. Please retry after {ip_lock} seconds.",
                headers={"Retry-After": str(ip_lock)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid officer credentials",
        )

    # 4. Successful login: reset only the client IP counter (global counter is NOT reset)
    global_rate_limiter.record_successful_officer_login(client_ip)
    token, expires_at = generate_officer_token(payload.name)
    return OfficerLoginResponse(
        token=token,
        expires_at=expires_at,
        officer=payload.name,
    )


router = APIRouter(
    prefix="/api/v1/officer",
    tags=["officer"],
    dependencies=[
        Depends(require_officer_key),
        Depends(rate_limit("officer", 120, 60, "officer")),
    ],
)


@router.get(
    "/applications",
    response_model=OfficerApplicationListPage,
    summary="List all applications across citizens with pagination",
    tags=["officer"],
    responses=make_error_responses(401, 403, 422, 429),
)
async def list_all_officer_applications(
    limit: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
) -> OfficerApplicationListPage:
    count_stmt = select(func.count(Application.id))
    total = (await db.execute(count_stmt)).scalar() or 0

    res = await db.execute(
        select(Application)
        .options(selectinload(Application.audit_logs))
        .order_by(Application.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    apps = res.scalars().all()
    return OfficerApplicationListPage(
        items=[ApplicationOut.model_validate(a) for a in apps],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/queue",
    response_model=OfficerQueueResponse,
    summary="Get filtered and prioritized officer review queue",
    tags=["officer"],
    responses=make_error_responses(401, 403, 422, 429),
)
async def get_officer_queue(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status (e.g. OFFICER_REVIEW)"),
    domain_filter: Optional[str] = Query(None, alias="domain", description="Filter by domain (e.g. welfare, scholarship)"),
    limit: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    sort: Literal["oldest", "newest", "status"] = Query("oldest", description="Sorting order: oldest, newest, status"),
    db: AsyncSession = Depends(get_db),
) -> OfficerQueueResponse:
    base_stmt = select(Application)
    if status_filter:
        base_stmt = base_stmt.where(Application.status == status_filter)
    if domain_filter:
        base_stmt = base_stmt.where(Application.domain == domain_filter)

    # Total count query using subquery
    count_stmt = select(func.count()).select_from(base_stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    # Sorting options
    if sort == "newest":
        stmt = base_stmt.order_by(Application.created_at.desc())
    elif sort == "status":
        stmt = base_stmt.order_by(Application.status.asc(), Application.created_at.asc())
    else:  # oldest (default)
        stmt = base_stmt.order_by(Application.created_at.asc())

    stmt = stmt.limit(limit).offset(offset)
    res = await db.execute(stmt)
    apps = res.scalars().all()

    queue_items: list[OfficerQueueItem] = []
    for app in apps:
        report = app.rule_report or {}
        summary = report.get("explanation") or f"Application for {app.scheme_code} ({app.domain})"
        passed_rules = report.get("passed_rules") or []
        failed_rules = report.get("failed_rules") or []
        missing_docs = report.get("missing_docs") or []

        queue_items.append(
            OfficerQueueItem(
                id=app.id,
                ref_no=app.ref_no,
                citizen_id=app.citizen_id,
                domain=app.domain,
                scheme_code=app.scheme_code,
                status=app.status,
                created_at=app.created_at,
                summary=summary,
                passed_checks=passed_rules,
                failed_checks=failed_rules,
                missing_docs=missing_docs,
            )
        )

    return OfficerQueueResponse(
        items=queue_items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/applications/{ref_no}",
    response_model=OfficerApplicationDetail,
    summary="Get detailed application record and verification audit trail",
    tags=["officer"],
    responses=make_error_responses(401, 403, 404, 429),
)
async def get_officer_application_detail(
    ref_no: str,
    db: AsyncSession = Depends(get_db),
) -> OfficerApplicationDetail:
    stmt = (
        select(Application)
        .where(Application.ref_no == ref_no)
        .options(selectinload(Application.audit_logs))
    )
    res = await db.execute(stmt)
    application = res.scalar_one_or_none()

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference '{ref_no}' not found",
        )

    # Fetch all documents for this citizen so criteria source documents can be resolved
    doc_res = await db.execute(
        select(VerifiedDocument)
        .where(VerifiedDocument.citizen_id == application.citizen_id)
        .order_by(VerifiedDocument.id.asc())
    )
    all_citizen_docs = doc_res.scalars().all()
    docs_by_id = {d.id: d for d in all_citizen_docs}
    docs_by_type = {d.doc_type: d for d in all_citizen_docs if d.is_current and d.status == "VERIFIED"}
    all_docs_by_type = {d.doc_type: d for d in all_citizen_docs if d.is_current and d.status == "VERIFIED"}

    # Extract channel and transcript_snippet from audit logs
    channel: Optional[str] = None
    transcript_snippet: Optional[str] = None
    for audit in application.audit_logs:
        if audit.details:
            if not channel and "channel" in audit.details:
                channel = audit.details["channel"]
            if not transcript_snippet and "transcript_snippet" in audit.details:
                transcript_snippet = audit.details["transcript_snippet"]

    # Enrich each criterion in rule_report["criteria_results"] with source vault document info
    enriched_report = dict(application.rule_report or {})
    criteria_results = list(enriched_report.get("criteria_results", []))
    enriched_criteria = []
    for criterion in criteria_results:
        c = dict(criterion)
        source_doc_ref = c.get("source_doc_id") or c.get("source_doc")
        matched_doc = None

        if isinstance(source_doc_ref, int) and source_doc_ref in docs_by_id:
            matched_doc = docs_by_id[source_doc_ref]
        elif isinstance(source_doc_ref, str) and source_doc_ref.isdigit() and int(source_doc_ref) in docs_by_id:
            matched_doc = docs_by_id[int(source_doc_ref)]
        elif isinstance(source_doc_ref, str) and source_doc_ref in docs_by_type:
            matched_doc = docs_by_type[source_doc_ref]
        elif isinstance(source_doc_ref, str) and source_doc_ref in all_docs_by_type:
            matched_doc = all_docs_by_type[source_doc_ref]
        else:
            field = c.get("field")
            for d in all_citizen_docs:
                if d.is_current and d.status == "VERIFIED" and d.extracted_data and field in d.extracted_data:
                    matched_doc = d
                    break

        if matched_doc:
            c["source_document"] = {
                "id": matched_doc.id,
                "doc_type": matched_doc.doc_type,
                "confidence": matched_doc.confidence,
                "warnings": matched_doc.warnings or [],
                "internal_flags": matched_doc.internal_flags or {},
            }
        else:
            c["source_document"] = None

        c["channel"] = channel
        c["transcript_snippet"] = transcript_snippet
        enriched_criteria.append(c)

    self_declared_criteria = [c for c in enriched_criteria if c.get("source") == "self_declared"]
    document_verified_criteria = [c for c in enriched_criteria if c.get("source") != "self_declared"]

    enriched_report["criteria_results"] = enriched_criteria
    enriched_report["self_declared_criteria"] = self_declared_criteria
    enriched_report["document_verified_criteria"] = document_verified_criteria
    enriched_report["verified_criteria"] = document_verified_criteria

    # Linked documents for the application
    vault_ids = application.vault_doc_ids or []
    linked_docs = [d for d in all_citizen_docs if d.id in vault_ids]

    app_dict = {
        "id": application.id,
        "ref_no": application.ref_no,
        "citizen_id": application.citizen_id,
        "domain": application.domain,
        "scheme_code": application.scheme_code,
        "form_data": application.form_data,
        "rule_report": enriched_report,
        "vault_doc_ids": application.vault_doc_ids,
        "status": application.status,
        "idempotency_key": application.idempotency_key,
        "decided_at": application.decided_at,
        "created_at": application.created_at,
        "updated_at": application.updated_at,
        "audit_logs": application.audit_logs,
        "documents": [OfficerDocumentOut.model_validate(d) for d in linked_docs],
        "channel": channel,
        "transcript_snippet": transcript_snippet,
        "self_declared_criteria": self_declared_criteria,
        "document_verified_criteria": document_verified_criteria,
    }
    return OfficerApplicationDetail.model_validate(app_dict)


@router.get(
    "/documents",
    response_model=OfficerDocumentListPage,
    summary="List submitted documents across citizens for officer review",
    tags=["officer"],
    responses=make_error_responses(401, 403, 422, 429),
)
async def list_officer_documents(
    status_filter: Optional[str] = Query("NEEDS_REVIEW", alias="status", description="Filter by status (e.g. NEEDS_REVIEW)"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
) -> OfficerDocumentListPage:
    stmt = select(VerifiedDocument)
    if status_filter:
        stmt = stmt.where(VerifiedDocument.status == status_filter)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = stmt.order_by(VerifiedDocument.id.desc()).limit(limit).offset(offset)
    docs = (await db.execute(stmt)).scalars().all()

    return OfficerDocumentListPage(
        items=[OfficerDocumentOut.model_validate(d) for d in docs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/documents/{doc_id}/decision",
    response_model=OfficerDocumentOut,
    summary="Record officer verification decision for a document",
    tags=["officer"],
    responses=make_error_responses(400, 401, 403, 404, 409, 422, 429),
)
async def decide_officer_document(
    doc_id: int,
    payload: OfficerDocumentDecisionIn,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_officer_key),
) -> OfficerDocumentOut:
    stmt = select(VerifiedDocument).where(VerifiedDocument.id == doc_id)
    doc = (await db.execute(stmt)).scalar_one_or_none()
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document with id {doc_id} not found",
        )

    # Only documents in NEEDS_REVIEW or PENDING can be decided (409 otherwise)
    if doc.status not in ("NEEDS_REVIEW", "PENDING"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document status is '{doc.status}'. Only documents in NEEDS_REVIEW or PENDING can be decided.",
        )

    now = datetime.now(timezone.utc)

    if payload.decision == "reject":
        if not payload.remarks or not payload.remarks.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Remarks are required when rejecting a document",
            )
        doc.status = "REJECTED"
        doc.is_current = False
    elif payload.decision == "approve":
        doc.status = "VERIFIED"
        doc.verified_at = now

        # Keep one is_current row per doc_type (superseding previous one)
        other_stmt = select(VerifiedDocument).where(
            VerifiedDocument.citizen_id == doc.citizen_id,
            VerifiedDocument.doc_type == doc.doc_type,
            VerifiedDocument.id != doc.id,
            VerifiedDocument.is_current == True,
        )
        other_docs = (await db.execute(other_stmt)).scalars().all()
        for od in other_docs:
            od.is_current = False
            od.status = "SUPERSEDED"
        doc.is_current = True

        # Re-evaluate that citizen's applications in MISSING_DOCS or OFFICER_REVIEW
        apps_stmt = (
            select(Application)
            .where(
                Application.citizen_id == doc.citizen_id,
                Application.status.in_(["MISSING_DOCS", "OFFICER_REVIEW"]),
            )
            .options(selectinload(Application.audit_logs))
        )
        apps_to_recheck = (await db.execute(apps_stmt)).scalars().all()

        vault = await get_citizen_vault(db, doc.citizen_id)
        vault_profile = vault.get("verified_profile", {})
        vault_documents = vault.get("documents", [])
        verified_doc_types = [d["doc_type"] for d in vault_documents]

        for app_to_check in apps_to_recheck:
            prev_status = app_to_check.status
            eval_result = evaluate_eligibility(
                scheme_code=app_to_check.scheme_code,
                vault_profile=vault_profile,
                verified_doc_types=verified_doc_types,
                extra_inputs=app_to_check.form_data,
                vault_documents=vault_documents,
                profile_sources=vault.get("profile_sources"),
            )
            new_app_status = eval_result["status"]
            app_to_check.status = new_app_status
            app_to_check.rule_report = eval_result
            app_to_check.vault_doc_ids = vault.get("doc_ids", [])
            app_to_check.updated_at = now
            if new_app_status in ("AUTO_APPROVED", "APPROVED", "REJECTED"):
                app_to_check.decided_at = now

            audit = AuditLog(
                application_id=app_to_check.id,
                actor=payload.officer_id or (actor if actor != "officer-key" else "officer"),
                action="DOCS_ADDED_RECHECK",
                details={
                    "doc_id": doc.id,
                    "doc_type": doc.doc_type,
                    "decision": "approve",
                    "previous_status": prev_status,
                    "new_status": new_app_status,
                    "rule_decision": eval_result.get("recommendation"),
                    "explanation": eval_result.get("explanation"),
                },
            )
            db.add(audit)

    # Record every decision in DocumentAudit
    doc_audit = DocumentAudit(
        doc_id=doc.id,
        officer_id=payload.officer_id or (actor if actor != "officer-key" else "officer"),
        decision=payload.decision,
        remarks=payload.remarks,
        created_at=now,
    )
    db.add(doc_audit)

    await db.commit()
    await db.refresh(doc)
    return OfficerDocumentOut.model_validate(doc)


@router.get(
    "/documents/{doc_id}",
    response_model=OfficerDocumentOut,
    summary="Get single document verification details",
    tags=["officer"],
    responses=make_error_responses(401, 403, 404, 429),
)
async def get_officer_document(
    doc_id: int,
    db: AsyncSession = Depends(get_db),
) -> OfficerDocumentOut:
    res = await db.execute(select(VerifiedDocument).where(VerifiedDocument.id == doc_id))
    doc = res.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return OfficerDocumentOut.model_validate(doc)


@router.get(
    "/citizens/{citizen_id}/documents",
    response_model=list[OfficerDocumentOut],
    summary="List all documents associated with a citizen profile",
    tags=["officer"],
    responses=make_error_responses(401, 403, 404, 422, 429),
)
async def get_officer_citizen_documents(
    citizen_id: int,
    db: AsyncSession = Depends(get_db),
) -> list[OfficerDocumentOut]:
    res = await db.execute(
        select(VerifiedDocument)
        .where(VerifiedDocument.citizen_id == citizen_id)
        .order_by(VerifiedDocument.id.asc())
    )
    docs = res.scalars().all()
    return [OfficerDocumentOut.model_validate(d) for d in docs]


@router.post(
    "/applications/{ref_no}/request-documents",
    response_model=ApplicationOut,
    summary="Request additional missing documents from citizen",
    tags=["officer"],
    responses=make_error_responses(400, 401, 403, 404, 409, 422, 429),
)
async def request_application_documents(
    ref_no: str,
    payload: OfficerRequestDocsIn,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_officer_key),
) -> ApplicationOut:
    """Request additional documents for an application in OFFICER_REVIEW or MISSING_DOCS."""
    allowed_types = set(CANONICAL_DOC_SCHEMAS.keys())
    invalid_types = [t for t in payload.doc_types if t not in allowed_types]
    if invalid_types or not payload.doc_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid document types: {invalid_types}. Allowed types: {sorted(list(allowed_types))}",
        )

    stmt = (
        select(Application)
        .where(Application.ref_no == ref_no)
        .options(selectinload(Application.audit_logs))
    )
    application = (await db.execute(stmt)).scalar_one_or_none()
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference '{ref_no}' not found",
        )

    if application.status not in ("OFFICER_REVIEW", "MISSING_DOCS"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot request documents for application in status '{application.status}'. Only allowed from OFFICER_REVIEW or MISSING_DOCS.",
        )

    now = datetime.now(timezone.utc)
    previous_status = application.status
    application.status = "MISSING_DOCS"
    application.updated_at = now

    audit = AuditLog(
        application_id=application.id,
        actor=payload.officer_id or (actor if actor != "officer-key" else "officer"),
        action="OFFICER_REQUEST_DOCS",
        details={
            "requested_doc_types": payload.doc_types,
            "message": payload.message,
            "previous_status": previous_status,
        },
    )
    db.add(audit)

    notif = Notification(
        citizen_id=application.citizen_id,
        type="DOCUMENTS_REQUESTED",
        message=payload.message,
        created_at=now,
        read_at=None,
    )
    db.add(notif)

    await db.commit()
    await db.refresh(application)
    return ApplicationOut.model_validate(application)


@router.post(
    "/applications/{ref_no}/decision",
    response_model=ApplicationOut,
    summary="Record officer approval or rejection decision on an application",
    tags=["officer"],
    responses=make_error_responses(400, 401, 403, 404, 409, 422, 429),
)
async def decide_officer_application(
    ref_no: str,
    payload: OfficerDecisionIn,
    db: AsyncSession = Depends(get_db),
    actor: str = Depends(require_officer_key),
) -> ApplicationOut:
    stmt = (
        select(Application)
        .where(Application.ref_no == ref_no)
        .options(selectinload(Application.audit_logs))
    )
    res = await db.execute(stmt)
    application = res.scalar_one_or_none()

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference '{ref_no}' not found",
        )

    previous_status = application.status
    new_status = payload.normalized_status

    # State Machine Rules:
    # 1. Final states: APPROVED, REJECTED, AUTO_APPROVED are immutable
    if previous_status in ("APPROVED", "REJECTED", "AUTO_APPROVED"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Application is in final state '{previous_status}' and cannot receive further decisions",
        )

    # 2. Allowed state transitions:
    #    OFFICER_REVIEW -> APPROVED, REJECTED, MISSING_DOCS
    #    MISSING_DOCS -> OFFICER_REVIEW
    allowed_transitions = {
        "OFFICER_REVIEW": {"APPROVED", "REJECTED", "MISSING_DOCS"},
        "MISSING_DOCS": {"OFFICER_REVIEW"},
    }
    allowed = allowed_transitions.get(previous_status, set())
    if new_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Invalid status transition from '{previous_status}' to '{new_status}'",
        )

    # Require remarks on reject
    if new_status == "REJECTED":
        if not payload.remarks or not payload.remarks.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Remarks are required when rejecting an application",
            )

    now = datetime.now(timezone.utc)
    application.status = new_status
    application.updated_at = now
    if new_status in ("APPROVED", "REJECTED"):
        application.decided_at = now

    audit = AuditLog(
        application_id=application.id,
        actor=payload.officer_id or (actor if actor != "officer-key" else "officer"),
        action=f"OFFICER_{new_status}",
        details={
            "decision": new_status,
            "remarks": payload.remarks or "",
            "previous_status": previous_status,
        },
    )
    db.add(audit)

    # Create a notification when an officer approves, rejects, or requests missing docs
    if new_status in ("APPROVED", "REJECTED"):
        notif_msg = (
            payload.remarks
            if payload.remarks
            else f"Your application {application.ref_no} for scheme '{application.scheme_code}' has been {new_status.lower()}."
        )
        notif = Notification(
            citizen_id=application.citizen_id,
            type=f"APPLICATION_{new_status}",
            message=notif_msg,
            created_at=now,
            read_at=None,
        )
        db.add(notif)
    elif new_status == "MISSING_DOCS":
        notif_msg = (
            payload.remarks
            if payload.remarks
            else f"Additional documents requested for application {application.ref_no}."
        )
        notif = Notification(
            citizen_id=application.citizen_id,
            type="DOCUMENTS_REQUESTED",
            message=notif_msg,
            created_at=now,
            read_at=None,
        )
        db.add(notif)

    await db.commit()
    await db.refresh(application)

    return ApplicationOut.model_validate(application)


@router.get(
    "/stats",
    response_model=OfficerStatsOut,
    summary="Retrieve application processing counts and SLA statistics",
    tags=["officer"],
    responses=make_error_responses(401, 403, 429),
)
async def get_officer_stats(
    db: AsyncSession = Depends(get_db),
) -> OfficerStatsOut:
    # 1. Use SQL aggregates for status counts and total
    status_stmt = select(Application.status, func.count(Application.id)).group_by(Application.status)
    status_rows = (await db.execute(status_stmt)).all()

    status_counts: dict[str, int] = {
        "AUTO_APPROVED": 0,
        "OFFICER_REVIEW": 0,
        "APPROVED": 0,
        "REJECTED": 0,
        "MISSING_DOCS": 0,
    }
    total = 0
    for st, count in status_rows:
        status_counts[st] = count
        total += count

    # 2. Average processing time: decided_at minus created_at for decided applications;
    # report avg_processing_time_seconds for manually decided applications (APPROVED/REJECTED)
    # and auto_approved_avg_seconds for auto-approved ones separately.
    # Drop negative durations as invalid clocks; no 0.0 -> 0.5s fabrication and no abs().
    decided_stmt = (
        select(Application.id, Application.status, Application.created_at, Application.decided_at)
        .where(
            Application.status.in_(["APPROVED", "REJECTED", "AUTO_APPROVED"]),
            Application.decided_at.is_not(None),
        )
    )
    decided_apps = (await db.execute(decided_stmt)).all()

    auto_ids = [app[0] for app in decided_apps if app[1] == "AUTO_APPROVED"]
    first_audits: dict[int, datetime] = {}
    if auto_ids:
        audit_stmt = (
            select(AuditLog.application_id, func.min(AuditLog.created_at))
            .where(AuditLog.application_id.in_(auto_ids))
            .group_by(AuditLog.application_id)
        )
        first_audits = dict((await db.execute(audit_stmt)).all())

    manual_durations: list[float] = []
    auto_durations: list[float] = []

    for app_id, st, created_at, decided_at in decided_apps:
        if st == "AUTO_APPROVED":
            first_audit_time = first_audits.get(app_id) or created_at
            dur = (decided_at - first_audit_time).total_seconds()
            if dur >= 0.0:
                auto_durations.append(dur)
        else:
            dur = (decided_at - created_at).total_seconds()
            if dur >= 0.0:
                manual_durations.append(dur)

    pct_auto = (status_counts.get("AUTO_APPROVED", 0) / total * 100.0) if total > 0 else 0.0
    avg_proc = (sum(manual_durations) / len(manual_durations)) if manual_durations else 0.0
    auto_avg = (sum(auto_durations) / len(auto_durations)) if auto_durations else 0.0

    # 3. Healthcare appointment counts
    app_stmt = select(HealthcareAppointment.status, func.count(HealthcareAppointment.id)).group_by(HealthcareAppointment.status)
    app_rows = (await db.execute(app_stmt)).all()
    appointment_counts: dict[str, int] = {"total": 0, "BOOKED": 0, "CANCELLED": 0}
    for st_val, count in app_rows:
        appointment_counts[st_val] = count
        appointment_counts["total"] += count

    return OfficerStatsOut(
        total_applications=total,
        status_counts=status_counts,
        percent_auto_approved=round(pct_auto, 2),
        avg_processing_time_seconds=round(avg_proc, 2),
        auto_approved_avg_seconds=round(auto_avg, 2),
        appointment_counts=appointment_counts,
    )


@router.get(
    "/appointments",
    response_model=AppointmentListPage,
    summary="List and filter all citizen healthcare appointments",
    tags=["officer"],
    responses=make_error_responses(400, 401, 403, 422, 429),
)
async def list_officer_appointments(
    facility_id: Optional[int] = Query(None, description="Filter by healthcare facility ID"),
    status: Optional[str] = Query(None, description="Filter by appointment status (BOOKED|CANCELLED)"),
    date: Optional[str] = Query(None, description="Filter by appointment date in YYYY-MM-DD (Asia/Kolkata)"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
) -> AppointmentListPage:
    """Officer endpoint to list and filter all citizen healthcare appointments with pagination."""
    base_stmt = select(HealthcareAppointment)
    if facility_id is not None:
        base_stmt = base_stmt.where(HealthcareAppointment.facility_id == facility_id)
    if status is not None and status.strip():
        base_stmt = base_stmt.where(HealthcareAppointment.status == status.strip().upper())

    stmt = (
        base_stmt
        .options(selectinload(HealthcareAppointment.facility))
        .order_by(HealthcareAppointment.created_at.desc())
    )
    all_apps = (await db.execute(stmt)).scalars().all()

    if date:
        date_clean = date.strip()
        kolkata_tz = get_kolkata_tz()
        filtered_apps = []
        for a in all_apps:
            a_utc = a.slot_time if a.slot_time.tzinfo else a.slot_time.replace(tzinfo=timezone.utc)
            if a_utc.astimezone(kolkata_tz).strftime("%Y-%m-%d") == date_clean:
                filtered_apps.append(a)
        total = len(filtered_apps)
        paged_apps = filtered_apps[offset : offset + limit]
    else:
        total = len(all_apps)
        paged_apps = all_apps[offset : offset + limit]

    items = [_appointment_to_schema(a) for a in paged_apps]
    return AppointmentListPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/calls",
    response_model=CallSessionListPage,
    summary="List and filter all citizen call and assist sessions",
    tags=["officer"],
    responses=make_error_responses(401, 403, 422, 429),
)
async def list_officer_calls(
    citizen_id: Optional[int] = Query(None, description="Filter by citizen ID"),
    status: Optional[str] = Query(None, description="Filter by status (ACTIVE|ENDED)"),
    from_date: Optional[datetime] = Query(None, alias="from", description="Filter calls starting on or after"),
    to_date: Optional[datetime] = Query(None, alias="to", description="Filter calls starting on or before"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort: str = Query("newest", description="Sorting: newest or oldest"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Officer endpoint to list and filter citizen call sessions with pagination."""
    turn_count_subq = (
        select(func.count(CallTurn.id))
        .where(CallTurn.session_id == CallSession.id)
        .correlate(CallSession)
        .scalar_subquery()
    )
    query = select(CallSession, turn_count_subq.label("turn_count"))
    count_query = select(func.count(CallSession.id))

    if citizen_id is not None:
        query = query.where(CallSession.citizen_id == citizen_id)
        count_query = count_query.where(CallSession.citizen_id == citizen_id)

    if status:
        query = query.where(CallSession.status == status.upper())
        count_query = count_query.where(CallSession.status == status.upper())

    if from_date:
        query = query.where(CallSession.started_at >= from_date)
        count_query = count_query.where(CallSession.started_at >= from_date)

    if to_date:
        query = query.where(CallSession.started_at <= to_date)
        count_query = count_query.where(CallSession.started_at <= to_date)

    total = (await db.execute(count_query)).scalar() or 0

    if sort.lower() == "oldest":
        query = query.order_by(CallSession.started_at.asc())
    else:
        query = query.order_by(CallSession.started_at.desc())

    query = query.offset(offset).limit(limit)
    res = await db.execute(query)
    rows = res.all()

    items = [
        {
            "id": s.id,
            "citizen_id": s.citizen_id,
            "channel": s.channel,
            "lang": s.lang,
            "started_at": s.started_at.isoformat() if s.started_at else None,
            "last_activity_at": s.last_activity_at.isoformat() if s.last_activity_at else None,
            "ended_at": s.ended_at.isoformat() if s.ended_at else None,
            "status": s.status,
            "end_reason": s.end_reason,
            "turn_count": int(turn_count or 0),
            "summary": s.summary,
            "summary_status": s.summary_status,
            "webhook_status": s.webhook_status,
        }
        for s, turn_count in rows
    ]

    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get(
    "/calls/{call_id}",
    response_model=CallSessionDetail,
    summary="Get officer view of call session, transcript, and summary",
    tags=["officer"],
    responses=make_error_responses(401, 403, 404, 429),
)
async def get_officer_call_detail(
    call_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Officer endpoint to view full call detail, transcript turns, and post-call summary."""
    stmt = (
        select(CallSession)
        .options(selectinload(CallSession.turns))
        .where(CallSession.id == call_id)
    )
    res = await db.execute(stmt)
    session = res.scalar_one_or_none()

    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call session not found",
        )

    sorted_turns = sorted(session.turns, key=lambda t: t.ts)

    return {
        "id": session.id,
        "citizen_id": session.citizen_id,
        "channel": session.channel,
        "lang": session.lang,
        "started_at": session.started_at.isoformat() if session.started_at else None,
        "last_activity_at": session.last_activity_at.isoformat() if session.last_activity_at else None,
        "ended_at": session.ended_at.isoformat() if session.ended_at else None,
        "status": session.status,
        "end_reason": session.end_reason,
        "turn_count": len(sorted_turns),
        "latency_stats": session.latency_stats,
        "summary": session.summary,
        "summary_status": session.summary_status,
        "webhook_status": session.webhook_status,
        "turns": [
            {
                "id": t.id,
                "session_id": t.session_id,
                "role": t.role,
                "text": t.text,
                "ts": t.ts.isoformat() if t.ts else None,
                "tool_calls": t.tool_calls,
                "application_ref": t.application_ref,
                "source": t.source,
            }
            for t in sorted_turns
        ],
    }

