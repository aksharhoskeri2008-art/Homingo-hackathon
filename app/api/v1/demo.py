from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.security import require_officer_key
from app.db.seed import reset_database

router = APIRouter(prefix="/api/v1/demo", tags=["Demo Controller"])


class PersonaOut(BaseModel):
    key: str
    name: str
    phone: str
    outcome: str
    scheme: str
    description: str
    expected_status: str


@router.post("/reset", status_code=status.HTTP_200_OK)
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
    return {"status": "ok", "message": "Demo database successfully reset and reseeded."}


@router.get("/personas", response_model=list[PersonaOut])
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
    ]
