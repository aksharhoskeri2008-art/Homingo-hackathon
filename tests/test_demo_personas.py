"""Comprehensive tests for the 10 demo personas, rule evaluation, officer document review, and seeding."""

from __future__ import annotations

import re

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter
from app.db.seed import reset_database, seed_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import Citizen

settings = get_settings()

PHONE_REGEX = re.compile(r"^(?:\+91)?[6-9]\d{9}$")
NAME_REGEX = re.compile(r"^[A-Za-z0-9 .'-]{2,100}$")


@pytest.fixture(autouse=True)
def reset_limits():
    global_rate_limiter.reset()
    yield
    global_rate_limiter.reset()


def _get_domain_and_endpoint(scheme_code: str) -> tuple[str, str]:
    if scheme_code in ("POST_MATRIC_MERIT", "FIRST_GEN_TECH"):
        return "scholarship", "/api/v1/scholarships/check"
    if scheme_code in ("MSME_RETAIL_SHOP", "FOOD_STALL_PERMIT"):
        return "shop", "/api/v1/shops/check"
    return "welfare", "/api/v1/welfare/check"


def _get_extra_inputs(scheme_code: str) -> dict[str, object]:
    if scheme_code == "MSME_RETAIL_SHOP":
        return {
            "employee_count": 5,
            "commercial_zone": True,
            "shop_name": "Demo Enterprises",
        }
    return {}


@pytest.mark.asyncio
async def test_all_personas_metadata_and_unique_phones():
    """Verify all 10 personas have valid metadata, names, and distinct mobile numbers."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/demo/personas")
        assert res.status_code == 200
        personas = res.json()
        assert len(personas) == 10, f"Expected 10 personas, got {len(personas)}"

        phones = [p["phone"] for p in personas]
        assert len(phones) == len(set(phones)), "Persona phones must be unique"

        for p in personas:
            assert PHONE_REGEX.match(p["phone"]), f"Invalid phone format: {p['phone']}"
            assert NAME_REGEX.match(p["name"]), f"Invalid name format: {p['name']}"
            assert p["key"], "Persona key must not be empty"
            assert p["outcome"], "Persona outcome must not be empty"
            assert p["scheme"], "Persona scheme must not be empty"
            assert p["description"], "Persona description must not be empty"
            assert p["expected_status"] in {
                "AUTO_APPROVED",
                "OFFICER_REVIEW",
                "MISSING_DOCS",
            }, f"Unexpected status: {p['expected_status']}"


@pytest.mark.asyncio
async def test_personas_login_consent_and_scheme_evaluation():
    """Test every persona can login via OTP, grant consent, and evaluate to their expected status."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/demo/personas")
        assert res.status_code == 200
        personas = res.json()

        for p in personas:
            global_rate_limiter.reset()
            # 1. Login with OTP
            r_login = await ac.post("/api/v1/auth/login", json={"phone": p["phone"], "otp": "123456"})
            assert r_login.status_code == 200, f"Login failed for {p['name']}: {r_login.text}"
            cid = r_login.json()["citizen_id"]
            token = r_login.json()["token"]
            headers = {"X-Citizen-Token": token}

            # 2. Grant domain consent
            domain, endpoint = _get_domain_and_endpoint(p["scheme"])
            r_consent = await ac.post(f"/api/v1/citizens/{cid}/consent", headers=headers, json={"purpose": domain})
            assert r_consent.status_code in (200, 201), f"Consent failed for {p['name']}: {r_consent.text}"

            # 3. Check scheme eligibility
            extra_in = _get_extra_inputs(p["scheme"])
            payload: dict[str, object] = {"citizen_id": cid, "scheme_code": p["scheme"]}
            if extra_in:
                payload["extra_inputs"] = extra_in

            r_check = await ac.post(
                endpoint,
                headers=headers,
                json=payload,
            )
            assert r_check.status_code == 200, f"Eligibility check failed for {p['name']}: {r_check.text}"
            check_data = r_check.json()
            assert check_data["status"] == p["expected_status"], (
                f"Mismatch for {p['name']} on scheme {p['scheme']}: "
                f"got {check_data['status']}, expected {p['expected_status']}"
            )


@pytest.mark.asyncio
async def test_fatima_begum_officer_approval_flow():
    """Verify Fatima Begum's mismatched income certificate flow:

    1. Fatima checks RATION_BPL -> status MISSING_DOCS (income certificate in NEEDS_REVIEW)
    2. Officer inspects queue, reviews and approves Fatima's income document
    3. Re-evaluating eligibility produces AUTO_APPROVED.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Reset DB first to have clean initial state
        await ac.post("/api/v1/demo/reset", headers={"X-Officer-Key": settings.OFFICER_API_KEY})

        # 1. Fatima logs in and grants consent
        r_login = await ac.post("/api/v1/auth/login", json={"phone": "9876543219", "otp": "123456"})
        assert r_login.status_code == 200
        fatima_cid = r_login.json()["citizen_id"]
        fatima_token = r_login.json()["token"]
        fatima_headers = {"X-Citizen-Token": fatima_token}

        await ac.post(
            f"/api/v1/citizens/{fatima_cid}/consent",
            headers=fatima_headers,
            json={"purpose": "welfare"},
        )

        # 2. Initial check -> MISSING_DOCS
        r_init_check = await ac.post(
            "/api/v1/welfare/check",
            headers=fatima_headers,
            json={"citizen_id": fatima_cid, "scheme_code": "RATION_BPL"},
        )
        assert r_init_check.status_code == 200
        assert r_init_check.json()["status"] == "MISSING_DOCS"
        assert "income" in r_init_check.json()["missing_docs"]

        # 3. Officer logs in
        r_officer_login = await ac.post(
            "/api/v1/officer/login",
            json={"name": "Officer K. Raman", "password": settings.OFFICER_PASSWORD},
        )
        assert r_officer_login.status_code == 200
        officer_token = r_officer_login.json()["token"]
        officer_headers = {"X-Officer-Token": officer_token}

        # 4. Officer lists documents in NEEDS_REVIEW
        r_docs = await ac.get("/api/v1/officer/documents?status=NEEDS_REVIEW", headers=officer_headers)
        assert r_docs.status_code == 200
        docs_list = r_docs.json()["items"]
        fatima_doc = next(
            (d for d in docs_list if d["citizen_id"] == fatima_cid and d["doc_type"] == "income"),
            None,
        )
        assert fatima_doc is not None, "Fatima's income certificate should be in NEEDS_REVIEW queue"
        assert fatima_doc["status"] == "NEEDS_REVIEW"

        # 5. Officer approves the document
        r_decision = await ac.post(
            f"/api/v1/officer/documents/{fatima_doc['id']}/decision",
            headers=officer_headers,
            json={
                "decision": "approve",
                "remarks": "Aadhaar and income certificate identity verified via gazette declaration",
                "officer_id": "Officer K. Raman",
            },
        )
        assert r_decision.status_code == 200
        assert r_decision.json()["status"] == "VERIFIED"

        # 6. Re-check Fatima's eligibility -> now AUTO_APPROVED
        r_recheck = await ac.post(
            "/api/v1/welfare/check",
            headers=fatima_headers,
            json={"citizen_id": fatima_cid, "scheme_code": "RATION_BPL"},
        )
        assert r_recheck.status_code == 200
        assert r_recheck.json()["status"] == "AUTO_APPROVED"
        assert r_recheck.json()["passed"] is True


@pytest.mark.asyncio
async def test_seed_idempotency_and_ten_citizens():
    """Verify seed_database is idempotent and results in exactly 10 citizens."""
    await seed_database()
    await seed_database()

    async with async_session_maker() as session:
        count = await session.scalar(select(func.count(Citizen.id)))
        assert count == 10, f"Expected 10 citizens after idempotent seed, found {count}"


@pytest.mark.asyncio
async def test_reset_restores_ten_citizens():
    """Verify reset_database properly drops and recreates all 10 citizens."""
    await reset_database()

    async with async_session_maker() as session:
        count = await session.scalar(select(func.count(Citizen.id)))
        assert count == 10, f"Expected 10 citizens after database reset, found {count}"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        res = await ac.get("/api/v1/demo/personas")
        assert res.status_code == 200
        assert len(res.json()) == 10
