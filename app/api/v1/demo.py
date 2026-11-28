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
    """List seeded demo personas corresponding to each target outcome."""
    return [
        PersonaOut(
            key="auto_approved",
            name="Aarav Gowda",
            phone="9876543210",
            outcome="Auto-Approved",
            scheme="RATION_BPL",
            description="Has verified Aadhaar & Income (Rs 1.2L). Meets all BPL ceiling (< Rs 1.5L) and Karnataka state criteria.",
            expected_status="AUTO_APPROVED",
        ),
        PersonaOut(
            key="officer_review",
            name="Rajesh Kumar",
            phone="9876543214",
            outcome="Officer Review",
            scheme="RATION_BPL",
            description="Senior citizen with Income Rs 2.5L exceeding BPL ceiling (Rs 1.5L). Sent to Officer Review queue.",
            expected_status="OFFICER_REVIEW",
        ),
        PersonaOut(
            key="missing_docs",
            name="Sunita Sharma",
            phone="9876543211",
            outcome="Missing Docs",
            scheme="POST_MATRIC_MERIT",
            description="High academic score (88.5%) but missing income certificate. Blocked on MISSING_DOCS.",
            expected_status="MISSING_DOCS",
        ),
        PersonaOut(
            key="shop_officer_review",
            name="Kavitha Murugan",
            phone="9876543212",
            outcome="Officer Review",
            scheme="MSME_RETAIL_SHOP",
            description="Shop owner with verified Aadhaar & shop lease. Self-declared criteria (employees, zone) require officer verification.",
            expected_status="OFFICER_REVIEW",
        ),
        PersonaOut(
            key="shop_missing_docs",
            name="David Fernandes",
            phone="9876543213",
            outcome="Missing Docs",
            scheme="MSME_RETAIL_SHOP",
            description="Prospective shop applicant with Aadhaar only. Missing required shop lease document.",
            expected_status="MISSING_DOCS",
        ),
        PersonaOut(
            key="health_auto_approved",
            name="Aarav Gowda",
            phone="9876543210",
            outcome="Auto-Approved",
            scheme="AYUSHMAN_LITE",
            description="Has verified Aadhaar & Income (Rs 1.2L <= Rs 5L) in Karnataka. Auto-approved for Ayushman Lite health coverage.",
            expected_status="AUTO_APPROVED",
        ),
        PersonaOut(
            key="health_appointment_booking",
            name="Sunita Sharma",
            phone="9876543211",
            outcome="Appointment Booked",
            scheme="AYUSHMAN_LITE",
            description="Resident in pincode 560037 booking pediatrics or general medicine doctor appointment.",
            expected_status="BOOKED",
        ),
    ]
