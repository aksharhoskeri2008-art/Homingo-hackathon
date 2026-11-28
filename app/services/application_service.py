from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal, Optional
import uuid

import re

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.pii import EMAIL_REGEX, PAN_REGEX
from app.models.entities import Application, AuditLog, Citizen
from app.services.consent_service import has_consent, record_consent
from app.services.rule_engine import UserInputValidationError, evaluate_eligibility, load_rules
from app.services.vault_service import get_citizen_vault

_AUDIT_AADHAAR_REGEX = re.compile(r"(?<![\d+])\d{4}[-\s]?\d{4}[-\s]?(\d{4})(?!\d)")
_AUDIT_PHONE_REGEX = re.compile(r"(?<!\d)([6-9]\d)\d{6}(\d{2})(?!\d)")


def mask_audit_text(text: Optional[str]) -> Optional[str]:
    """Truncate text to 200 chars and mask PII (Aadhaar as XXXX-XXXX-last4, phone as first2XXXXXXlast2, PAN, Email)."""
    if not text:
        return text
    truncated = text[:200]
    s = EMAIL_REGEX.sub("[REDACTED_EMAIL]", truncated)
    s = PAN_REGEX.sub("[REDACTED_PAN]", s)
    s = _AUDIT_AADHAAR_REGEX.sub(r"XXXX-XXXX-\1", s)
    s = _AUDIT_PHONE_REGEX.sub(r"\1XXXXXX\2", s)
    return s


async def create_application(
    db: AsyncSession,
    citizen: Citizen,
    scheme_code: str,
    form_data: Optional[dict[str, Any]] = None,
    channel: Literal["api", "assist", "voice"] = "api",
    transcript_snippet: Optional[str] = None,
    idempotency_key: Optional[str] = None,
    domain: Optional[str] = None,
    vault_doc_ids: Optional[list[int]] = None,
) -> tuple[Application, bool]:
    """Unified service for creating applications across API, Assist, and Voice channels.

    Returns:
        tuple[Application, bool]: (application, is_newly_created)
    """
    # 1. Resolve domain from scheme definition; validate if domain was explicitly passed
    all_schemes = load_rules()
    target_scheme = next((s for s in all_schemes if s.get("code") == scheme_code), None)
    if not target_scheme:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown scheme '{scheme_code}'",
        )
    scheme_domain = target_scheme.get("domain", "welfare")
    if domain is not None and domain != scheme_domain:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Scheme '{scheme_code}' belongs to domain '{scheme_domain}', but '{domain}' was provided",
        )
    resolved_domain = scheme_domain

    # 2. Idempotency Key Replay Check (same citizen + key returns existing application with 200)
    if idempotency_key:
        stmt_idem = (
            select(Application)
            .where(
                Application.citizen_id == citizen.id,
                Application.idempotency_key == idempotency_key,
            )
            .options(selectinload(Application.audit_logs))
        )
        res_idem = await db.execute(stmt_idem)
        existing_idem = res_idem.scalar_one_or_none()
        if existing_idem is not None:
            return existing_idem, False

    # 3. Duplicate Protection Check
    active_statuses = ("OFFICER_REVIEW", "MISSING_DOCS", "AUTO_APPROVED", "APPROVED")
    dup_stmt = (
        select(Application)
        .where(
            Application.citizen_id == citizen.id,
            Application.scheme_code == scheme_code,
            Application.status.in_(active_statuses),
        )
        .order_by(Application.created_at.desc())
    )
    dup_res = await db.execute(dup_stmt)
    existing_active = dup_res.scalars().first()
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"An active application for scheme '{scheme_code}' already exists.",
                "ref_no": existing_active.ref_no,
                "status": existing_active.status,
            },
        )

    # 4. Consent Validation / Auto-recording
    consented = await has_consent(db, citizen_id=citizen.id, purpose=resolved_domain)
    if channel in ("assist", "voice"):
        if not consented:
            masked_evidence = mask_audit_text(transcript_snippet)
            await record_consent(
                db=db,
                citizen_id=citizen.id,
                purpose=resolved_domain,
                evidence=masked_evidence,
            )
    else:  # channel == "api"
        if not consented:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Consent required: Citizen has not granted consent to share vault documents for '{resolved_domain}' applications.",
            )

    # 5. Retrieve vault and evaluate rules
    vault = await get_citizen_vault(db, citizen.id)
    if vault_doc_ids:
        citizen_vault_ids = set(vault.get("doc_ids", []))
        if not set(vault_doc_ids).issubset(citizen_vault_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="One or more vault_doc_ids do not belong to citizen or do not exist",
            )
    vault_profile = vault.get("verified_profile", {})
    vault_documents = vault.get("documents", [])
    verified_doc_types = [d["doc_type"] for d in vault_documents]

    try:
        eval_result = evaluate_eligibility(
            scheme_code=scheme_code,
            vault_profile=vault_profile,
            verified_doc_types=verified_doc_types,
            extra_inputs=form_data,
            vault_documents=vault_documents,
            profile_sources=vault.get("profile_sources"),
        )
    except UserInputValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"field": exc.field, "message": exc.message},
        ) from exc

    # If domain is shop and required user inputs are missing, reject with 422 and create no row
    if resolved_domain == "shop" and eval_result.get("missing_inputs"):
        missing = eval_result["missing_inputs"]
        raise HTTPException(
            status_code=422,
            detail={
                "message": f"Missing required user inputs for shop scheme '{scheme_code}': {', '.join(missing)}",
                "missing_inputs": missing,
            },
        )

    initial_status = eval_result["status"]
    linked_doc_ids = vault_doc_ids if vault_doc_ids else vault.get("doc_ids", [])

    # Shop applications store only the validated user_inputs in form_data
    if resolved_domain == "shop":
        user_inputs_raw = target_scheme.get("user_inputs", [])
        allowed_keys = {u["field"] if isinstance(u, dict) else u for u in user_inputs_raw}
        stored_form_data = {k: v for k, v in (form_data or {}).items() if k in allowed_keys}
    else:
        stored_form_data = form_data or {}

    # 6. Generate unique ref_no with collision retry (up to 3 times)
    ref_no = None
    for _ in range(3):
        candidate_ref = f"APP-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
        ref_check = await db.execute(select(Application).where(Application.ref_no == candidate_ref))
        if ref_check.scalars().first() is None:
            ref_no = candidate_ref
            break
    if not ref_no:
        ref_no = f"APP-{datetime.now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    # 7. Create Application
    now_utc = datetime.now(timezone.utc)
    decided_at = now_utc if initial_status in ("AUTO_APPROVED", "APPROVED", "REJECTED") else None
    application = Application(
        ref_no=ref_no,
        citizen_id=citizen.id,
        domain=resolved_domain,
        scheme_code=scheme_code,
        form_data=stored_form_data,
        rule_report=eval_result,
        vault_doc_ids=linked_doc_ids,
        idempotency_key=idempotency_key,
        status=initial_status,
        decided_at=decided_at,
    )
    db.add(application)
    await db.flush()

    # 8. Write AuditLog entry
    audit_actor = f"citizen:{citizen.id}" if channel in ("assist", "voice") else "system"
    audit_action = f"APPLICATION_SUBMITTED_{channel.upper()}" if channel != "api" else "APPLICATION_SUBMITTED"
    audit_details = {
        "channel": channel,
        "initial_status": initial_status,
        "rule_decision": eval_result.get("recommendation"),
        "explanation": eval_result.get("explanation"),
        "passed_rules_count": len(eval_result.get("passed_rules", [])),
        "failed_rules_count": len(eval_result.get("failed_rules", [])),
        "ignored_inputs": eval_result.get("ignored_inputs", []),
        "self_declared_fields": eval_result.get("self_declared_fields", []),
        "transcript_snippet": mask_audit_text(transcript_snippet),
    }

    audit_entry = AuditLog(
        application_id=application.id,
        actor=audit_actor,
        action=audit_action,
        details=audit_details,
    )
    db.add(audit_entry)
    await db.commit()

    # Query refreshed application with eager loaded audit logs
    query = (
        select(Application)
        .where(Application.id == application.id)
        .options(selectinload(Application.audit_logs))
    )
    refreshed_app = (await db.execute(query)).scalar_one()
    return refreshed_app, True
