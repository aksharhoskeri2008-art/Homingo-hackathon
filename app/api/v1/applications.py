from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Application, AuditLog, Citizen, Notification
from app.schemas.application import (
    ApplicationCreate,
    ApplicationOut,
    CitizenApplicationListPage,
    CitizenNotificationListPage,
    NotificationOut,
)
from app.schemas.error import make_error_responses
from app.services.application_service import create_application
from app.services.rule_engine import evaluate_eligibility
from app.services.vault_service import get_citizen_vault

router = APIRouter(prefix="/api/v1")


@router.post(
    "/applications",
    response_model=ApplicationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a scheme benefit or license application",
    tags=["applications"],
    dependencies=[Depends(rate_limit("app_submission", 10, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 409, 422, 429),
)
async def submit_application(
    payload: ApplicationCreate,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    # 1. Authorization: Citizen can only submit for their own profile
    if current_citizen.id != payload.citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only submit applications for your own citizen profile",
        )

    # 2. Call unified application service
    app, is_created = await create_application(
        db=db,
        citizen=current_citizen,
        scheme_code=payload.scheme_code,
        form_data=payload.form_data,
        channel="api",
        idempotency_key=idempotency_key,
        domain=payload.domain,
        vault_doc_ids=payload.vault_doc_ids,
    )

    # Requirement 3: Same key from same citizen returns original application with 200
    if not is_created:
        response.status_code = status.HTTP_200_OK

    return ApplicationOut.model_validate(app)


@router.get(
    "/applications/{ref_no}",
    response_model=ApplicationOut,
    summary="Retrieve application status and history by reference number",
    tags=["applications"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 404, 429),
)
async def get_application_status(
    ref_no: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    query = (
        select(Application)
        .where(Application.ref_no == ref_no)
        .options(selectinload(Application.audit_logs))
    )
    res = await db.execute(query)
    application = res.scalar_one_or_none()

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference number '{ref_no}' not found",
        )

    # Citizen can only view their own applications (do not reveal existence to other citizens)
    if current_citizen.id != application.citizen_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference number '{ref_no}' not found",
        )

    return ApplicationOut.model_validate(application)


@router.get(
    "/citizens/{citizen_id}/applications",
    response_model=CitizenApplicationListPage,
    summary="List paginated benefit applications for citizen",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 422, 429),
)
async def list_citizen_applications(
    citizen_id: int,
    limit: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> CitizenApplicationListPage:
    """List paginated applications for a citizen. Own citizen only (403 otherwise)."""
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only view your own applications",
        )

    # Total count query
    count_stmt = (
        select(func.count())
        .select_from(Application)
        .where(Application.citizen_id == citizen_id)
    )
    total = (await db.execute(count_stmt)).scalar() or 0

    # Paginated items query (newest first)
    query = (
        select(Application)
        .where(Application.citizen_id == citizen_id)
        .options(selectinload(Application.audit_logs))
        .order_by(Application.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    apps = (await db.execute(query)).scalars().all()

    return CitizenApplicationListPage(
        items=[ApplicationOut.model_validate(a) for a in apps],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/applications/{ref_no}/documents-added",
    response_model=ApplicationOut,
    summary="Re-evaluate application after new documents are uploaded",
    tags=["applications"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 404, 409, 429),
)
async def recheck_documents_added(
    ref_no: str,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> ApplicationOut:
    """Re-run the rule engine on current vault for applications in MISSING_DOCS status."""
    query = (
        select(Application)
        .where(Application.ref_no == ref_no)
        .options(selectinload(Application.audit_logs))
    )
    res = await db.execute(query)
    application = res.scalar_one_or_none()

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application with reference '{ref_no}' not found",
        )

    if application.citizen_id != current_citizen.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only update your own applications",
        )

    if application.status != "MISSING_DOCS":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot recheck application with status '{application.status}'. Only applications in 'MISSING_DOCS' can be rechecked.",
        )

    # Re-run rule engine on current vault
    vault = await get_citizen_vault(db, current_citizen.id)
    vault_profile = vault.get("verified_profile", {})
    vault_documents = vault.get("documents", [])
    verified_doc_types = [d["doc_type"] for d in vault_documents]

    eval_result = evaluate_eligibility(
        scheme_code=application.scheme_code,
        vault_profile=vault_profile,
        verified_doc_types=verified_doc_types,
        extra_inputs=application.form_data,
        vault_documents=vault_documents,
        profile_sources=vault.get("profile_sources"),
    )
    new_status = eval_result["status"]
    previous_status = application.status

    application.status = new_status
    application.rule_report = eval_result
    application.vault_doc_ids = vault.get("doc_ids", [])
    application.updated_at = datetime.now(timezone.utc)
    if new_status in ("AUTO_APPROVED", "APPROVED", "REJECTED"):
        application.decided_at = datetime.now(timezone.utc)
    else:
        application.decided_at = None

    audit = AuditLog(
        application_id=application.id,
        actor=f"citizen:{current_citizen.id}",
        action="DOCS_ADDED_RECHECK",
        details={
            "previous_status": previous_status,
            "new_status": new_status,
            "rule_decision": eval_result.get("recommendation"),
            "explanation": eval_result.get("explanation"),
            "passed_rules_count": len(eval_result.get("passed_rules", [])),
            "failed_rules_count": len(eval_result.get("failed_rules", [])),
        },
    )
    db.add(audit)
    await db.commit()

    # Re-fetch with audit logs
    refreshed = (await db.execute(query)).scalar_one()
    return ApplicationOut.model_validate(refreshed)


@router.get(
    "/citizens/{citizen_id}/notifications",
    response_model=CitizenNotificationListPage,
    summary="List paginated notifications for citizen",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 422, 429),
)
async def list_citizen_notifications(
    citizen_id: int,
    limit: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> CitizenNotificationListPage:
    """List notifications for a citizen (own only, newest first, unread count in response)."""
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only view your own notifications",
        )

    total_stmt = (
        select(func.count())
        .select_from(Notification)
        .where(Notification.citizen_id == citizen_id)
    )
    total = (await db.execute(total_stmt)).scalar() or 0

    unread_stmt = (
        select(func.count())
        .select_from(Notification)
        .where(Notification.citizen_id == citizen_id, Notification.read_at.is_(None))
    )
    unread_count = (await db.execute(unread_stmt)).scalar() or 0

    stmt = (
        select(Notification)
        .where(Notification.citizen_id == citizen_id)
        .order_by(Notification.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    notifs = (await db.execute(stmt)).scalars().all()

    return CitizenNotificationListPage(
        items=[NotificationOut.model_validate(n) for n in notifs],
        total=total,
        unread_count=unread_count,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/citizens/{citizen_id}/notifications/{id}/read",
    response_model=NotificationOut,
    summary="Mark citizen notification as read",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 404, 429),
)
async def mark_notification_as_read(
    citizen_id: int,
    id: int,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> NotificationOut:
    """Mark a notification as read (own only)."""
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only mark your own notifications as read",
        )

    stmt = select(Notification).where(
        Notification.id == id,
        Notification.citizen_id == citizen_id,
    )
    notif = (await db.execute(stmt)).scalar_one_or_none()
    if notif is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notification with id {id} not found",
        )

    if notif.read_at is None:
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(notif)

    return NotificationOut.model_validate(notif)
