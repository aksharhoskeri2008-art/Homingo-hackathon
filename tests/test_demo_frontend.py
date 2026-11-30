import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.db.seed import seed_database
from app.main import app

settings = get_settings()


@pytest.mark.asyncio
async def test_frontend_static_serving():
    """Verify that /demo-ui and /static/index.html serve the frontend correctly."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/demo-ui")
        assert res.status_code == 200
        assert "text/html" in res.headers.get("content-type", "")
        assert "GovAI Voice Platform" in res.text
        assert "CitizenVault" in res.text

        res_static = await ac.get("/static/index.html")
        assert res_static.status_code == 200
        assert "GovAI Voice Platform" in res_static.text


@pytest.mark.asyncio
async def test_demo_reset_and_personas():
    """Verify POST /api/v1/demo/reset and GET /api/v1/demo/personas."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Reset endpoint requires X-Officer-Key
        res_no_key = await ac.post("/api/v1/demo/reset")
        assert res_no_key.status_code == 401

        res = await ac.post("/api/v1/demo/reset", headers={"X-Officer-Key": settings.OFFICER_API_KEY})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"

        # Personas endpoint
        res_personas = await ac.get("/api/v1/demo/personas")
        assert res_personas.status_code == 200
        personas = res_personas.json()
        assert len(personas) >= 5

        keys = [p["key"] for p in personas]
        assert "auto_approved" in keys
        assert "officer_review" in keys
        assert "missing_docs" in keys
        assert "shop_officer_review" in keys
        assert "shop_missing_docs" in keys
        assert "telugu_scholarship" in keys
        assert "senior_pension" in keys
        assert "onboarding_new" in keys
        assert "borderline_income_review" in keys
        assert "mismatched_doc_review" in keys

        statuses = [p["expected_status"] for p in personas]
        assert "AUTO_APPROVED" in statuses
        assert "OFFICER_REVIEW" in statuses
        assert "MISSING_DOCS" in statuses


@pytest.mark.asyncio
async def test_seeded_personas_applications():
    """Verify that the 3 demo applications exist for each target outcome."""
    await seed_database()
    headers = {"X-Officer-Key": settings.OFFICER_API_KEY}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Auto-approved demo app
        res_auto = await ac.get("/api/v1/officer/applications/APP-DEMO-AUTO-01", headers=headers)
        assert res_auto.status_code == 200
        auto_data = res_auto.json()
        assert auto_data["status"] == "AUTO_APPROVED"
        assert len(auto_data["rule_report"]["criteria_results"]) == 2
        assert all(c["passed"] for c in auto_data["rule_report"]["criteria_results"])

        # 2. Officer-review demo app
        res_review = await ac.get("/api/v1/officer/applications/APP-DEMO-REVIEW-02", headers=headers)
        assert res_review.status_code == 200
        review_data = res_review.json()
        assert review_data["status"] == "OFFICER_REVIEW"
        failed = [c for c in review_data["rule_report"]["criteria_results"] if not c["passed"]]
        assert len(failed) > 0
        assert failed[0]["field"] == "annual_income"

        # 3. Missing-docs demo app
        res_missing = await ac.get("/api/v1/officer/applications/APP-DEMO-MISSING-03", headers=headers)
        assert res_missing.status_code == 200
        missing_data = res_missing.json()
        assert missing_data["status"] == "MISSING_DOCS"
        assert "income" in missing_data["rule_report"]["missing_docs"]
