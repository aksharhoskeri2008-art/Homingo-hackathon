import pytest
import httpx
from unittest.mock import patch

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.seed import reset_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import Citizen, Notification, VerifiedDocument
from app.services.doc_verifier import extract_document_fields
from app.services.rule_engine import evaluate_eligibility
from app.services.vault_service import get_citizen_vault, match_names

OFFICER_HEADERS = {"X-Officer-Key": get_settings().OFFICER_API_KEY}


# ==============================================================================
# 1. PERSONA-AWARE MOCK EXTRACTION & FILENAME HINTS
# ==============================================================================

@pytest.mark.asyncio
async def test_persona_aware_mock_extraction_seeded() -> None:
    """Seeded persona phone returns that citizen's realistic fields with names matching full_name."""
    # Sunita Sharma: 9876543211
    citizen_sunita = Citizen(id=2, full_name="Sunita Sharma", phone="9876543211", pincode="560037", preferred_lang="hi-IN")
    res = await extract_document_fields(
        file_bytes=b"%PDF dummy",
        mime_type="application/pdf",
        doc_type="aadhaar",
        citizen=citizen_sunita,
    )
    assert res["source"] == "mock"
    assert res["fields"]["name"] == "Sunita Sharma"
    assert res["fields"]["pincode"] == "560037"

    # Kavitha Murugan: 9876543212
    citizen_kavitha = Citizen(id=4, full_name="Kavitha Murugan", phone="9876543212", pincode="560078", preferred_lang="ta-IN")
    res_lease = await extract_document_fields(
        file_bytes=b"%PDF dummy",
        mime_type="application/pdf",
        doc_type="shop_lease",
        citizen=citizen_kavitha,
    )
    assert res_lease["fields"]["owner_name"] == "Kavitha Murugan"
    assert res_lease["fields"]["area_sqft"] == 350


@pytest.mark.asyncio
async def test_persona_aware_mock_extraction_unknown_phone() -> None:
    """Unknown phone gets generic mock with name and owner_name set to citizen.full_name."""
    citizen_unknown = Citizen(id=99, full_name="Pooja Hegde", phone="9988776655", pincode="560025", preferred_lang="kn-IN")
    res_aadhaar = await extract_document_fields(
        file_bytes=b"%PDF dummy",
        mime_type="application/pdf",
        doc_type="aadhaar",
        citizen=citizen_unknown,
    )
    assert res_aadhaar["fields"]["name"] == "Pooja Hegde"

    res_lease = await extract_document_fields(
        file_bytes=b"%PDF dummy",
        mime_type="application/pdf",
        doc_type="shop_lease",
        citizen=citizen_unknown,
    )
    assert res_lease["fields"]["owner_name"] == "Pooja Hegde"


@pytest.mark.asyncio
async def test_filename_hints_override_fields() -> None:
    """income_95000.png overrides annual_income and marksheet_72.png overrides percentage."""
    citizen = Citizen(id=1, full_name="Aarav Gowda", phone="9876543210", pincode="560001", preferred_lang="kn-IN")

    # Income hint
    res_inc = await extract_document_fields(
        file_bytes=b"\x89PNG dummy",
        mime_type="image/png",
        doc_type="income",
        citizen=citizen,
        filename="income_95000.png",
    )
    assert res_inc["fields"]["annual_income"] == 95000

    # Marksheet hint
    res_mark = await extract_document_fields(
        file_bytes=b"\x89PNG dummy",
        mime_type="image/png",
        doc_type="marksheet",
        citizen=citizen,
        filename="marksheet_72.png",
    )
    assert res_mark["fields"]["percentage"] == 72.0


# ==============================================================================
# 2. NAME MATCHING
# ==============================================================================

def test_name_matching_order_independence() -> None:
    """Order independent: 'Gowda Aarav' matches 'Aarav Gowda'."""
    matched, score = match_names("Gowda Aarav", "Aarav Gowda")
    assert matched is True
    assert score == 1.0


def test_name_matching_initials() -> None:
    """Single-letter initial matches any full token starting with that letter."""
    matched1, score1 = match_names("A. Gowda", "Aarav Gowda")
    assert matched1 is True
    assert score1 == 1.0

    matched2, score2 = match_names("R. Kumar", "Rajesh Kumar")
    assert matched2 is True
    assert score2 == 1.0


def test_name_matching_titles_and_punctuation() -> None:
    """Punctuation stripped, casefolded, and titles (shri, smt, mr, mrs, ms, dr) stripped."""
    matched1, score1 = match_names("Shri Aarav Gowda", "Aarav Gowda")
    assert matched1 is True
    assert score1 == 1.0

    matched2, score2 = match_names("Dr. Rajesh Kumar", "Rajesh Kumar")
    assert matched2 is True
    assert score2 == 1.0

    matched3, score3 = match_names("Smt. Sunita Sharma", "Sunita Sharma")
    assert matched3 is True
    assert score3 == 1.0

    matched4, score4 = match_names("KAVITHA, MURUGAN", "kavitha murugan")
    assert matched4 is True
    assert score4 == 1.0


def test_name_matching_negative() -> None:
    """Completely different names must not match."""
    matched, score = match_names("Sunita Sharma", "Aarav Gowda")
    assert matched is False
    assert score < 0.5


# ==============================================================================
# 3. PROFILE MERGE PRECEDENCE & PROFILE_SOURCES
# ==============================================================================

@pytest.mark.asyncio
async def test_profile_merge_precedence_and_sources() -> None:
    """Precedence guarantees correct doc owns field, and profile_sources maps field to doc_id."""
    await reset_database()
    async with async_session_maker() as session:
        cit = Citizen(
            full_name="Pooja Hegde",
            phone="9811223344",
            pincode="560025",
            preferred_lang="kn-IN",
        )
        session.add(cit)
        await session.flush()
        cid = cit.id

        # Aadhaar: provides name, dob, address, pincode, state
        aadhaar = VerifiedDocument(
            citizen_id=cid,
            doc_type="aadhaar",
            doc_hash="hash_aadhaar_precedence",
            extracted_data={
                "name": "Pooja Hegde",
                "dob": "1995-05-15",
                "address": "12 Aadhaar Road",
                "pincode": "560025",
                "id_last4": "4321",
                "state": "Karnataka",
            },
            confidence=0.99,
            status="VERIFIED",
            is_current=True,
        )
        session.add(aadhaar)

        # Shop lease: has address and owner_name, but aadhaar owns name and address
        lease = VerifiedDocument(
            citizen_id=cid,
            doc_type="shop_lease",
            doc_hash="hash_lease_precedence",
            extracted_data={
                "name": "Lease Business Name",
                "address": "99 Commercial St",
                "shop_address": "99 Commercial St",
                "owner_name": "Pooja Hegde",
                "area_sqft": 450,
            },
            confidence=0.98,
            status="VERIFIED",
            is_current=True,
        )
        session.add(lease)

        # Income doc: owns annual_income
        income = VerifiedDocument(
            citizen_id=cid,
            doc_type="income",
            doc_hash="hash_income_precedence",
            extracted_data={
                "annual_income": 95000,
                "address": "Income Tax Office Rd",
            },
            confidence=0.97,
            status="VERIFIED",
            is_current=True,
        )
        session.add(income)
        await session.commit()
        await session.refresh(aadhaar)
        await session.refresh(lease)
        await session.refresh(income)

        vault = await get_citizen_vault(session, cid)

    profile = vault["verified_profile"]
    sources = vault["profile_sources"]

    # Aadhaar precedence
    assert profile["name"] == "Pooja Hegde"
    assert sources["name"] == aadhaar.id
    assert profile["address"] == "12 Aadhaar Road"
    assert sources["address"] == aadhaar.id

    # Shop lease precedence
    assert profile["area_sqft"] == 450
    assert sources["area_sqft"] == lease.id
    assert profile["shop_address"] == "99 Commercial St"
    assert sources["shop_address"] == lease.id

    # Income precedence
    assert profile["annual_income"] == 95000
    assert sources["annual_income"] == income.id

    # Check that evaluate_eligibility populates source_doc_id using profile_sources
    eval_res = evaluate_eligibility(
        scheme_code="RATION_BPL",
        vault_profile=profile,
        verified_doc_types=["aadhaar", "income"],
        vault_documents=vault["documents"],
        profile_sources=sources,
    )
    for crit in eval_res["criteria_results"]:
        if crit["field"] == "annual_income":
            assert crit["source_doc_id"] == income.id
        elif crit["field"] == "state":
            assert crit["source_doc_id"] == aadhaar.id


# ==============================================================================
# 4. OFFICER FIXES
# ==============================================================================

@pytest.mark.asyncio
async def test_officer_applications_pagination() -> None:
    """GET /api/v1/officer/applications returns paginated response with limit, offset, total."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/officer/applications?limit=2&offset=0", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()
        assert "items" in data
        assert "total" in data
        assert data["limit"] == 2
        assert data["offset"] == 0
        assert data["total"] >= 3
        assert len(data["items"]) == 2


@pytest.mark.asyncio
async def test_officer_detail_only_resolves_current_verified_docs() -> None:
    """Detail view resolves missing source_doc_id only against current VERIFIED documents."""
    await reset_database()
    async with async_session_maker() as session:
        # Add an old superseded unverified document with annual_income
        old_doc = VerifiedDocument(
            citizen_id=3,
            doc_type="income",
            doc_hash="hash_old_income",
            extracted_data={"annual_income": 250000},
            confidence=0.5,
            status="SUPERSEDED",
            is_current=False,
        )
        session.add(old_doc)
        await session.commit()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/officer/applications/APP-DEMO-REVIEW-02", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()
        report = data["rule_report"]
        for crit in report["criteria_results"]:
            if crit.get("source_document"):
                # Must be a current verified document, not the superseded one
                doc_info = crit["source_document"]
                assert doc_info["id"] != old_doc.id


@pytest.mark.asyncio
async def test_officer_decision_missing_docs_creates_notification() -> None:
    """POST /decision transitioning to MISSING_DOCS creates a Notification for the citizen."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/officer/applications/APP-DEMO-REVIEW-02/decision",
            json={"action": "MISSING_DOCS", "remarks": "Need latest ITR receipt"},
            headers=OFFICER_HEADERS,
        )
        assert res.status_code == 200
        assert res.json()["status"] == "MISSING_DOCS"

        # Check citizen 3 notification was created
        async with async_session_maker() as session:
            notifs = (await session.execute(
                select(Notification).where(
                    Notification.citizen_id == 3,
                    Notification.type == "DOCUMENTS_REQUESTED",
                )
            )).scalars().all()
            assert len(notifs) >= 1
            assert "Need latest ITR receipt" in notifs[-1].message


@pytest.mark.asyncio
async def test_officer_stats_separate_metrics_no_fabrication() -> None:
    """Stats reports avg_processing_time_seconds and auto_approved_avg_seconds separately without 0.5 fabrication."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/officer/stats", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()
        # Seeded dataset has 1 AUTO_APPROVED application and 0 manually decided applications
        assert data["auto_approved_avg_seconds"] > 0.0
        assert data["avg_processing_time_seconds"] == 0.0


# ==============================================================================
# 5. SMALL FIXES
# ==============================================================================

@pytest.mark.asyncio
async def test_static_index_missing_returns_404_json() -> None:
    """GET /demo-ui when index.html is missing returns JSON 404 rather than 500."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        with patch("pathlib.Path.is_file", return_value=False):
            res = await client.get("/demo-ui")
            assert res.status_code == 404
            assert res.headers["content-type"].startswith("application/json")
            assert "Index page not found" in res.json()["detail"]


@pytest.mark.asyncio
async def test_health_endpoints_via_router() -> None:
    """Both /health and /api/v1/health/deps work via health_router."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res_health = await client.get("/health")
        assert res_health.status_code == 200
        assert res_health.json() == {"status": "ok", "db": "connected"}

        res_deps = await client.get("/api/v1/health/deps", headers=OFFICER_HEADERS)
        assert res_deps.status_code == 200
        assert "mock_voice" in res_deps.json()


@pytest.mark.asyncio
async def test_citizen_notifications_pagination() -> None:
    """GET /api/v1/citizens/{citizen_id}/notifications supports limit and offset."""
    await reset_database()
    async with async_session_maker() as session:
        for i in range(5):
            session.add(Notification(
                citizen_id=1,
                type="ALERT",
                message=f"Test notification {i}",
            ))
        await session.commit()

    token = generate_citizen_token(1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(
            "/api/v1/citizens/1/notifications?limit=2&offset=1",
            headers={"X-Citizen-Token": token},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["limit"] == 2
        assert data["offset"] == 1
        assert len(data["items"]) == 2
        assert data["total"] >= 5


@pytest.mark.asyncio
async def test_other_citizen_application_returns_404() -> None:
    """GET /api/v1/applications/{ref_no} returns 404 (not 403) when accessed by another citizen."""
    await reset_database()
    token_citizen2 = generate_citizen_token(2)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # APP-DEMO-AUTO-01 belongs to citizen 1 (Aarav Gowda)
        res = await client.get(
            "/api/v1/applications/APP-DEMO-AUTO-01",
            headers={"X-Citizen-Token": token_citizen2},
        )
        assert res.status_code == 404
        assert "not found" in res.json()["detail"].lower()
