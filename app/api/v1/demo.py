from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter, rate_limit
from app.core.security import require_officer_key
from app.db.seed import reset_database
from app.schemas.demo import DemoResetResponse, PersonaOut
from app.schemas.error import make_error_responses

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


@router.post(
    "/reset",
    response_model=DemoResetResponse,
    status_code=status.HTTP_200_OK,
    summary="Reset and reseed demo database with fresh profiles and documents",
    tags=["demo"],
    dependencies=[Depends(rate_limit("officer", 120, 60, "officer"))],
    responses=make_error_responses(401, 403, 429),
)
async def reset_demo_endpoint(
    officer_key: str = Depends(require_officer_key),
) -> dict[str, str]:
    """Reset and reseed demo database with fresh citizen profiles, documents, and applications."""
    settings = get_settings()
    if not settings.DEMO_MODE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: /demo/reset is only available when DEMO_MODE=true",
        )
    await reset_database()
    global_rate_limiter.reset()
    return {"status": "ok", "message": "Demo database successfully reset and reseeded."}


@router.get(
    "/personas",
    response_model=list[PersonaOut],
    summary="List seeded demo personas corresponding to each target outcome",
    tags=["demo"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(400, 429),
)
async def list_seeded_personas() -> list[PersonaOut]:
    """List seeded demo personas corresponding to each target outcome, ordered by scene."""
    return [
        # Scene 1: Onboarding & Document Vault
        PersonaOut(
            key="onboarding_new",
            name="Anita Desai",
            phone="9876543217",
            outcome="Missing Docs",
            scheme="RATION_BPL",
            description="New citizen with no pre-loaded documents. Perfect for live onboarding and document vault upload demo.",
            expected_status="MISSING_DOCS",
        ),
        # Scene 1 & 2: Verified Vault & Welfare Auto-Approval
        PersonaOut(
            key="auto_approved",
            name="Aarav Gowda",
            phone="9876543210",
            outcome="Auto-Approved",
            scheme="RATION_BPL",
            description="Has verified Aadhaar & Income (Rs 1.2L). Meets all BPL ceiling (< Rs 1.5L) and Karnataka state criteria.",
            expected_status="AUTO_APPROVED",
        ),
        # Scene 2 & 3: Merit Scholarship & Telugu Voice Flow
        PersonaOut(
            key="telugu_scholarship",
            name="Priya Reddy",
            phone="9876543215",
            outcome="Auto-Approved",
            scheme="POST_MATRIC_MERIT",
            description="Merit college student (92% marks, Income Rs 80k). Demonstrates Telugu voice flow & merit scholarship auto-approval.",
            expected_status="AUTO_APPROVED",
        ),
        # Scene 2: Senior Citizen Pension Auto-Approval
        PersonaOut(
            key="senior_pension",
            name="Mohammed Irfan",
            phone="9876543216",
            outcome="Auto-Approved",
            scheme="PENSION_SENIOR",
            description="Senior citizen (age 66, Income Rs 90k, 25 yrs resident). Auto-approved for senior pension & BPL food security.",
            expected_status="AUTO_APPROVED",
        ),
        # Scene 2: Scholarship Missing Documents
        PersonaOut(
            key="missing_docs",
            name="Sunita Sharma",
            phone="9876543211",
            outcome="Missing Docs",
            scheme="POST_MATRIC_MERIT",
            description="High academic score (88.5%) but missing income certificate. Blocked on MISSING_DOCS.",
            expected_status="MISSING_DOCS",
        ),
        # Scene 2 & 5: Commercial Shop Self-Declared Audit
        PersonaOut(
            key="shop_officer_review",
            name="Kavitha Murugan",
            phone="9876543212",
            outcome="Officer Review",
            scheme="MSME_RETAIL_SHOP",
            description="Shop owner with verified Aadhaar & shop lease. Self-declared criteria (employees, zone) require officer verification.",
            expected_status="OFFICER_REVIEW",
        ),
        # Scene 4: Primary Healthcare Discovery & Booking
        PersonaOut(
            key="shop_missing_docs",
            name="David Fernandes",
            phone="9876543213",
            outcome="Missing Docs",
            scheme="MSME_RETAIL_SHOP",
            description="Citizen in Shivajinagar booking primary healthcare consultations and exploring trade licenses.",
            expected_status="MISSING_DOCS",
        ),
        # Scene 5: Officer Review Discretionary Threshold
        PersonaOut(
            key="officer_review",
            name="Rajesh Kumar",
            phone="9876543214",
            outcome="Officer Review",
            scheme="RATION_BPL",
            description="Senior citizen with Income Rs 2.5L exceeding BPL ceiling (Rs 1.5L). Sent to Officer Review queue.",
            expected_status="OFFICER_REVIEW",
        ),
        # Scene 5: Borderline Income Scrutiny (+1 Rupee Over Limit)
        PersonaOut(
            key="borderline_income_review",
            name="Suresh Babu",
            phone="9876543218",
            outcome="Officer Review",
            scheme="RATION_BPL",
            description="Income Rs 1,50,001 exceeds BPL ceiling (Rs 1.5L) by exactly 1 rupee. Demonstrates explainable officer scrutiny.",
            expected_status="OFFICER_REVIEW",
        ),
        # Scene 5: Name Mismatch Document Scrutiny Desk
        PersonaOut(
            key="mismatched_doc_review",
            name="Fatima Begum",
            phone="9876543219",
            outcome="Missing Docs",
            scheme="RATION_BPL",
            description="Name mismatch on income certificate (Fatimah Beegum Shaikh Ahmed). Held in officer document queue until approval.",
            expected_status="MISSING_DOCS",
        ),
    ]
