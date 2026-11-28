from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.application import RuleCheckResult, SchemeCheckRequest
from app.schemas.error import make_error_responses
from app.schemas.scheme import SchemeDefinitionOut
from app.services.consent_service import has_consent
from app.services.rule_engine import UserInputValidationError, evaluate_eligibility, load_rules
from app.services.vault_service import get_citizen_vault

router = APIRouter(prefix="/api/v1", tags=["schemes"])


@router.get(
    "/schemes",
    response_model=list[SchemeDefinitionOut],
    summary="List configured benefit schemes and eligibility rules",
    tags=["schemes"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(400, 422, 429),
)
async def list_schemes(
    domain: Optional[str] = Query(None, description="Filter schemes by domain, e.g. welfare or scholarship")
) -> list[dict[str, Any]]:
    return load_rules(domain=domain)


async def _run_scheme_check(
    payload: SchemeCheckRequest,
    expected_domain: Optional[str],
    current_citizen: Citizen,
    db: AsyncSession,
) -> RuleCheckResult:
    # 1. Authorization check: Citizen can only check for their own profile
    if current_citizen.id != payload.citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only check schemes for your own citizen profile",
        )

    # 2. Check scheme exists and domain matches
    schemes = load_rules()
    scheme = next((s for s in schemes if s.get("code") == payload.scheme_code), None)
    if scheme is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scheme '{payload.scheme_code}' not found",
        )

    if expected_domain and scheme.get("domain") != expected_domain:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Scheme '{payload.scheme_code}' belongs to domain '{scheme.get('domain')}', expected '{expected_domain}'",
        )

    # 3. Check Consent Record (citizen_id, purpose, timestamp) before sharing vault docs
    purpose = expected_domain or scheme.get("domain", "scheme_application")
    consented = await has_consent(db, citizen_id=payload.citizen_id, purpose=purpose)
    if not consented:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Consent required: Citizen has not consented to share vault documents for '{purpose}' purpose.",
        )

    # 4. Retrieve citizen vault
    vault = await get_citizen_vault(db, payload.citizen_id)
    vault_profile = vault.get("verified_profile", {})
    verified_doc_types = [d["doc_type"] for d in vault.get("documents", [])]
    vault_documents = vault.get("documents", [])

    # 5. Evaluate eligibility with decision policy
    try:
        eval_result = evaluate_eligibility(
            scheme_code=payload.scheme_code,
            vault_profile=vault_profile,
            verified_doc_types=verified_doc_types,
            extra_inputs=payload.extra_inputs,
            vault_documents=vault_documents,
            profile_sources=vault.get("profile_sources"),
        )
    except UserInputValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"field": exc.field, "message": exc.message},
        ) from exc

    rec = eval_result["recommendation"]
    eval_status: str = eval_result["status"]

    return RuleCheckResult(
        rule_name=payload.scheme_code,
        passed=(rec == "AUTO_APPROVED"),
        recommendation=rec,
        status=eval_status,
        missing_docs=eval_result.get("missing_docs", []),
        missing_inputs=eval_result.get("missing_inputs", []),
        passed_rules=eval_result.get("passed_rules", []),
        failed_rules=eval_result.get("failed_rules", []),
        ignored_inputs=eval_result.get("ignored_inputs", []),
        self_declared_fields=eval_result.get("self_declared_fields", []),
        details=eval_result,
    )


@router.post(
    "/welfare/check",
    response_model=RuleCheckResult,
    summary="Evaluate citizen eligibility for a welfare scheme",
    tags=["schemes"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 422, 429),
)
async def check_welfare_eligibility(
    payload: SchemeCheckRequest,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> RuleCheckResult:
    return await _run_scheme_check(payload, expected_domain="welfare", current_citizen=current_citizen, db=db)


@router.post(
    "/scholarships/check",
    response_model=RuleCheckResult,
    summary="Evaluate citizen eligibility for a scholarship scheme",
    tags=["schemes"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 422, 429),
)
async def check_scholarship_eligibility(
    payload: SchemeCheckRequest,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> RuleCheckResult:
    return await _run_scheme_check(payload, expected_domain="scholarship", current_citizen=current_citizen, db=db)


@router.post(
    "/shops/check",
    response_model=RuleCheckResult,
    summary="Evaluate citizen eligibility for a commercial shop license",
    tags=["schemes"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 422, 429),
)
async def check_shops_eligibility(
    payload: SchemeCheckRequest,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> RuleCheckResult:
    """Canonical shop eligibility check endpoint."""
    return await _run_scheme_check(payload, expected_domain="shop", current_citizen=current_citizen, db=db)


@router.post(
    "/shop/check",
    response_model=RuleCheckResult,
    summary="Deprecated alias to evaluate shop license eligibility",
    tags=["schemes"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 422, 429),
    include_in_schema=False,
    deprecated=True,
)
async def check_shop_eligibility(
    payload: SchemeCheckRequest,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> RuleCheckResult:
    """Deprecated alias for /shops/check, hidden from OpenAPI schema."""
    return await _run_scheme_check(payload, expected_domain="shop", current_citizen=current_citizen, db=db)
