import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.security import generate_citizen_token
from app.db import session as db_session
from app.db.seed import seed_database
from app.main import app
from app.models.entities import Application, Citizen
from app.services.assist_service import classify_confirmation


def test_classify_confirmation_unit():
    """Unit tests for classify_confirmation covering en, hi, kn and negative phrases."""
    # Negated / uncertain phrases -> AMBIGUOUS (not CONFIRM!)
    assert classify_confirmation("I'm not sure") == "AMBIGUOUS"
    assert classify_confirmation("not sure") == "AMBIGUOUS"
    assert classify_confirmation("maybe") == "AMBIGUOUS"
    assert classify_confirmation("dont know") == "AMBIGUOUS"

    # Whole-word confirmation in English
    assert classify_confirmation("sure") == "CONFIRM"
    assert classify_confirmation("yes") == "CONFIRM"
    assert classify_confirmation("yeah, please submit") == "CONFIRM"
    assert classify_confirmation("ok") == "CONFIRM"
    assert classify_confirmation("proceed") == "CONFIRM"

    # Whole-word confirmation in Hindi
    assert classify_confirmation("haan") == "CONFIRM"
    assert classify_confirmation("हाँ") == "CONFIRM"
    assert classify_confirmation("sahi") == "CONFIRM"

    # Whole-word confirmation in Kannada
    assert classify_confirmation("houdu") == "CONFIRM"
    assert classify_confirmation("ಹೌದು") == "CONFIRM"
    assert classify_confirmation("kandita") == "CONFIRM"

    # Rejection: "no" should match, but "know" must NOT match rejection!
    assert classify_confirmation("no") == "REJECT"
    assert classify_confirmation("don't submit") == "REJECT"
    assert classify_confirmation("nahi") == "REJECT"
    assert classify_confirmation("नहीं") == "REJECT"
    assert classify_confirmation("illa") == "REJECT"
    assert classify_confirmation("ಇಲ್ಲ") == "REJECT"

    # "I know" or "not" must not trigger false rejection
    assert classify_confirmation("I know about this") == "AMBIGUOUS"


@pytest.mark.asyncio
async def test_im_not_sure_does_not_submit():
    """Test requirement 1: 'I'm not sure' must not submit an application."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Turn 1: Apply for RATION_BPL (sets pending confirmation)
        res1 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={
                "citizen_id": 1,
                "message": "Apply for RATION_BPL",
                "lang": "en",
            },
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]
        assert res1.json()["application_ref"] is None

        # Turn 2: Ambiguous reply "I'm not sure"
        res2 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={
                "citizen_id": 1,
                "message": "I'm not sure",
                "session_id": sid,
                "lang": "en",
            },
        )
        assert res2.status_code == 200
        data2 = res2.json()
        # Must NEVER submit!
        assert data2["application_ref"] is None
        # Must ask again with YES / NO options
        assert "yes" in data2["reply"].lower()
        assert "no" in data2["reply"].lower()


@pytest.mark.asyncio
async def test_scholarship_confirm_uses_domain_scholarship():
    """Test requirement 4: scholarship confirm uses domain 'scholarship' instead of 'welfare'."""
    await seed_database()

    # Create citizen matching mock document name Aarav Gowda with marksheet
    async with db_session.async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone="9876500011",
            pincode="560001",
            preferred_lang="en",
        )
        session.add(citizen)
        await session.flush()
        cid = citizen.id
        await session.commit()

    token = generate_citizen_token(cid)

    # Upload aadhaar, income, marksheet for scholarship
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        await ac.post(
            "/api/v1/documents/verify",
            headers=h,
            data={"citizen_id": str(cid), "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", b"\x89PNG\r\n\x1a\n_sch_aadhaar_" + str(cid).encode(), "image/png")},
        )
        await ac.post(
            "/api/v1/documents/verify",
            headers=h,
            data={"citizen_id": str(cid), "doc_type": "income"},
            files={"file": ("income.pdf", b"%PDF-1.4_sch_income_" + str(cid).encode(), "application/pdf")},
        )
        await ac.post(
            "/api/v1/documents/verify",
            headers=h,
            data={"citizen_id": str(cid), "doc_type": "marksheet"},
            files={"file": ("marksheet.pdf", b"%PDF-1.4_sch_marks_" + str(cid).encode(), "application/pdf")},
        )

        # Apply for POST_MATRIC_MERIT
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": cid, "message": "Apply for POST_MATRIC_MERIT"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        # Confirm submission
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": cid, "message": "YES, submit", "session_id": sid},
        )
        assert res2.status_code == 200
        ref_no = res2.json()["application_ref"]
        assert ref_no is not None

        # Verify application record in database has domain "scholarship"
        async with db_session.async_session_maker() as session:
            stmt = select(Application).where(Application.ref_no == ref_no)
            res_app = await session.execute(stmt)
            app_obj = res_app.scalar_one_or_none()
            assert app_obj is not None
            assert app_obj.domain == "scholarship"


@pytest.mark.asyncio
async def test_another_citizens_session_id_returns_404():
    """Test requirement 5: Using another citizen's session_id returns 404."""
    await seed_database()
    token1 = generate_citizen_token(1)
    token2 = generate_citizen_token(2)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Citizen 1 creates a session
        res1 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token1},
            json={"citizen_id": 1, "message": "Hello"},
        )
        assert res1.status_code == 200
        sid_1 = res1.json()["session_id"]

        # Citizen 2 attempts to hijack Citizen 1's session_id
        res2 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token2},
            json={"citizen_id": 2, "message": "What is my vault status?", "session_id": sid_1},
        )
        assert res2.status_code == 404
        assert "session not found" in res2.json()["detail"].lower()


@pytest.mark.asyncio
async def test_failed_criteria_citizen_not_told_good_news():
    """Test requirement 3: A failed-criteria citizen in OFFICER_REVIEW is NOT told 'good news'."""
    await seed_database()

    # Create citizen who fails RATION_BPL income ceiling (> 150000)
    async with db_session.async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone="9876500012",
            pincode="560001",
            preferred_lang="en",
        )
        session.add(citizen)
        await session.flush()
        cid = citizen.id
        await session.commit()

    token = generate_citizen_token(cid)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        await ac.post(
            "/api/v1/documents/verify",
            headers=h,
            data={"citizen_id": str(cid), "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", b"\x89PNG\r\n\x1a\n_rich_aadhaar_" + str(cid).encode(), "image/png")},
        )
        # Mock high-income certificate (Rs 3,00,000 exceeds Rs 1,50,000 limit for RATION_BPL)
        from unittest.mock import patch
        with patch(
            "app.services.vault_service.extract_document_fields",
            return_value={
                "fields": {
                    "name": "Aarav Gowda",
                    "annual_income": 300000,
                    "issue_date": "2024-01-01",
                    "valid_till": "2027-01-01",
                },
                "confidence": 0.95,
                "is_legible": True,
                "warnings": [],
                "source": "live",
            },
        ):
            await ac.post(
                "/api/v1/documents/verify",
                headers=h,
                data={"citizen_id": str(cid), "doc_type": "income"},
                files={"file": ("income.pdf", b"%PDF-1.4_high_income_" + str(cid).encode(), "application/pdf")},
            )

        # Check eligibility for RATION_BPL
        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": cid, "message": "Am I eligible for RATION_BPL?"},
        )
        assert res.status_code == 200
        reply = res.json()["reply"]

        # MUST NOT say "Good news! You meet the eligibility criteria"
        assert "good news" not in reply.lower()
        # Must explain the failed criteria and offer officer review
        assert "do not meet" in reply.lower() or "annual_income" in reply.lower()
        assert "officer review" in reply.lower()


@pytest.mark.asyncio
async def test_check_my_vault_returns_vault_summary():
    """Test requirement 2: 'check my vault' returns vault summary, not defaulting to PENSION_SENIOR."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token},
            json={"citizen_id": 1, "message": "Check my vault", "lang": "en"},
        )
        assert res.status_code == 200
        reply = res.json()["reply"]

        # Must return vault summary, NOT PENSION_SENIOR eligibility
        assert "vault" in reply.lower() or "verified documents" in reply.lower()
        assert "pension_senior" not in reply.lower()
