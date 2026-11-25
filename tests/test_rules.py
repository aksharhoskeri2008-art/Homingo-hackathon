from datetime import date
import httpx
import pytest

from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app
from app.schemas.vault_fields import ALL_CANONICAL_FIELDS, CANONICAL_DOC_SCHEMAS
from app.services.rule_engine import evaluate_eligibility, load_rules


def test_all_rules_use_canonical_vault_fields() -> None:
    schemes = load_rules()
    assert len(schemes) > 0, "No rules were loaded from app/rules/"

    for scheme in schemes:
        scheme_code = scheme.get("code")
        required_docs = scheme.get("required_docs", [])
        for doc_type in required_docs:
            assert (
                doc_type in CANONICAL_DOC_SCHEMAS
            ), f"Scheme '{scheme_code}' requires unknown doc_type '{doc_type}'"

        criteria = scheme.get("criteria", [])
        assert len(criteria) > 0, f"Scheme '{scheme_code}' has no criteria defined"
        for criterion in criteria:
            field = criterion.get("field")
            assert (
                field in ALL_CANONICAL_FIELDS
            ), f"Scheme '{scheme_code}' references non-canonical field '{field}' not in {ALL_CANONICAL_FIELDS}"


def test_boundary_values_and_structured_criteria_results() -> None:
    current_year = date.today().year

    # 1. Age exactly 60 (boundary for PENSION_SENIOR age >= 60)
    senior_dob = f"{current_year - 60}-01-01"
    vault_profile_60 = {
        "annual_income": 120000,
        "state": "Karnataka",
        "years_resident": 10,
        "dob": senior_dob,
    }
    docs_pension = ["aadhaar", "income", "domicile"]
    vault_docs = [
        {"id": 101, "doc_type": "aadhaar", "confidence": 0.95, "extracted_data": {"dob": senior_dob}},
        {"id": 102, "doc_type": "income", "confidence": 0.95, "extracted_data": {"annual_income": 120000, "valid_till": "2029-12-31"}},
        {"id": 103, "doc_type": "domicile", "confidence": 0.95, "extracted_data": {"state": "Karnataka", "years_resident": 10}},
    ]

    res_60 = evaluate_eligibility("PENSION_SENIOR", vault_profile_60, docs_pension, vault_documents=vault_docs)
    assert res_60["status"] == "AUTO_APPROVED"
    assert res_60["recommendation"] == "AUTO_APPROVED"
    assert len(res_60["failed_rules"]) == 0

    # Structured criteria check
    for item in res_60["criteria_results"]:
        assert "field" in item
        assert "expected" in item
        assert "actual" in item
        assert "passed" in item
        assert "reason" in item
        assert "source_doc_id" in item

    age_crit = next(c for c in res_60["criteria_results"] if c["field"] == "age")
    assert age_crit["passed"] is True
    assert age_crit["actual"] == 60
    assert age_crit["source_doc_id"] == 101

    # 2. Age 59 (below cutoff by 1 year) -> clear rule failure -> OFFICER_REVIEW (never auto-REJECT)
    underage_dob = f"{current_year - 59}-01-01"
    profile_59 = dict(vault_profile_60, dob=underage_dob)
    res_59 = evaluate_eligibility("PENSION_SENIOR", profile_59, docs_pension, vault_documents=vault_docs)
    assert res_59["status"] == "OFFICER_REVIEW"
    assert res_59["recommendation"] == "OFFICER_REVIEW"
    assert "Forwarded for officer review due to rule mismatch" in res_59["explanation"]

    # 3. Income exactly at limit (150000 for RATION_BPL <= 150000)
    profile_income_exact = {
        "annual_income": 150000,
        "state": "Karnataka",
    }
    docs_bpl = ["aadhaar", "income"]
    vault_bpl_docs = [
        {"id": 201, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"state": "Karnataka"}},
        {"id": 202, "doc_type": "income", "confidence": 0.95, "extracted_data": {"annual_income": 150000, "valid_till": "2029-12-31"}},
    ]
    res_income_limit = evaluate_eligibility("RATION_BPL", profile_income_exact, docs_bpl, vault_documents=vault_bpl_docs)
    assert res_income_limit["status"] == "AUTO_APPROVED"
    assert res_income_limit["recommendation"] == "AUTO_APPROVED"

    # 4. Income 1 INR above limit (150001 for RATION_BPL) -> OFFICER_REVIEW
    profile_income_over = dict(profile_income_exact, annual_income=150001)
    res_income_over = evaluate_eligibility("RATION_BPL", profile_income_over, docs_bpl, vault_documents=vault_bpl_docs)
    assert res_income_over["status"] == "OFFICER_REVIEW"
    assert res_income_over["recommendation"] == "OFFICER_REVIEW"


def test_expiration_and_low_confidence_policy() -> None:
    profile = {
        "annual_income": 120000,
        "state": "Karnataka",
    }
    docs = ["aadhaar", "income"]

    # 1. Expired document -> OFFICER_REVIEW with explanation
    expired_vault_docs = [
        {"id": 301, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"state": "Karnataka"}},
        {"id": 302, "doc_type": "income", "confidence": 0.95, "extracted_data": {"annual_income": 120000, "valid_till": "2020-01-01"}},
    ]
    res_expired = evaluate_eligibility("RATION_BPL", profile, docs, vault_documents=expired_vault_docs)
    assert res_expired["status"] == "OFFICER_REVIEW"
    assert res_expired["recommendation"] == "OFFICER_REVIEW"
    assert "expired document(s)" in res_expired["explanation"]

    # 2. Low confidence document (< 0.9) -> OFFICER_REVIEW with explanation
    low_conf_docs = [
        {"id": 301, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"state": "Karnataka"}},
        {"id": 302, "doc_type": "income", "confidence": 0.85, "extracted_data": {"annual_income": 120000, "valid_till": "2029-12-31"}},
    ]
    res_low_conf = evaluate_eligibility("RATION_BPL", profile, docs, vault_documents=low_conf_docs)
    assert res_low_conf["status"] == "OFFICER_REVIEW"
    assert res_low_conf["recommendation"] == "OFFICER_REVIEW"
    assert "confidence below 0.90" in res_low_conf["explanation"]


@pytest.mark.asyncio
async def test_schemes_listing() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res_all = await client.get("/api/v1/schemes")
        assert res_all.status_code == 200
        assert len(res_all.json()) >= 5

        res_welfare = await client.get("/api/v1/schemes?domain=welfare")
        assert res_welfare.status_code == 200
        assert all(s["domain"] == "welfare" for s in res_welfare.json())

        res_schol = await client.get("/api/v1/schemes?domain=scholarship")
        assert res_schol.status_code == 200
        schol_schemes = res_schol.json()
        assert all(s["domain"] == "scholarship" for s in schol_schemes)
        assert any(s["code"] == "POST_MATRIC_MERIT" for s in schol_schemes)


@pytest.mark.asyncio
async def test_rule_evaluation_statuses_via_api() -> None:
    await seed_database()
    token1 = generate_citizen_token(1)
    token2 = generate_citizen_token(2)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. AUTO_APPROVED Case: Citizen 1 for RATION_BPL
        res_approved = await client.post(
            "/api/v1/welfare/check",
            json={"citizen_id": 1, "scheme_code": "RATION_BPL"},
            headers={"X-Citizen-Token": token1},
        )
        assert res_approved.status_code == 200
        data_approved = res_approved.json()
        assert data_approved["passed"] is True
        assert data_approved["status"] == "AUTO_APPROVED"
        assert data_approved["recommendation"] == "AUTO_APPROVED"
        assert len(data_approved["missing_docs"]) == 0

        # 2. OFFICER_REVIEW Case on Rule Mismatch: Citizen 1 (age ~36) for PENSION_SENIOR (never auto-REJECT)
        res_review = await client.post(
            "/api/v1/welfare/check",
            json={"citizen_id": 1, "scheme_code": "PENSION_SENIOR"},
            headers={"X-Citizen-Token": token1},
        )
        assert res_review.status_code == 200
        data_review = res_review.json()
        assert data_review["passed"] is False
        assert data_review["status"] == "OFFICER_REVIEW"
        assert data_review["recommendation"] == "OFFICER_REVIEW"
        assert len(data_review["failed_rules"]) > 0

        # 3. MISSING_DOCS Case: Citizen 2 (Sunita Sharma) for POST_MATRIC_MERIT (missing income)
        res_missing = await client.post(
            "/api/v1/scholarships/check",
            json={"citizen_id": 2, "scheme_code": "POST_MATRIC_MERIT"},
            headers={"X-Citizen-Token": token2},
        )
        assert res_missing.status_code == 200
        data_missing = res_missing.json()
        assert data_missing["passed"] is False
        assert data_missing["status"] == "MISSING_DOCS"
        assert data_missing["recommendation"] == "MISSING_DOCS"
        assert "income" in data_missing["missing_docs"]


@pytest.mark.asyncio
async def test_cross_scheme_document_reuse() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a student citizen matching mock document name "Aarav Gowda"
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Aarav Gowda",
                "phone": "9777112233",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        citizen_id = c_res.json()["id"]
        token = generate_citizen_token(citizen_id)
        headers = {"X-Citizen-Token": token}

        # Grant consents for welfare and scholarship
        await client.post(
            f"/api/v1/citizens/{citizen_id}/consent",
            json={"purpose": "welfare"},
            headers=headers,
        )
        await client.post(
            f"/api/v1/citizens/{citizen_id}/consent",
            json={"purpose": "scholarship"},
            headers=headers,
        )

        # 2. Upload Aadhaar once
        aadhaar_data = b"\x89PNG_aadhaar_reuse_test_" + str(citizen_id).encode()
        await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", aadhaar_data, "image/png")},
            headers=headers,
        )

        # 3. Upload Income Certificate once (income=120000, valid till 2027)
        income_data = b"%PDF-1.4_income_reuse_test_" + str(citizen_id).encode()
        await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "income"},
            files={"file": ("income.pdf", income_data, "application/pdf")},
            headers=headers,
        )

        # 4. Upload Marksheet once (percentage=88.5%)
        marksheet_data = b"%PDF-1.4_marksheet_reuse_test_" + str(citizen_id).encode()
        await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "marksheet"},
            files={"file": ("marksheet.pdf", marksheet_data, "application/pdf")},
            headers=headers,
        )

        # 5. Check Welfare Scheme (RATION_BPL) -> uses vaulted Aadhaar + Income
        welfare_res = await client.post(
            "/api/v1/welfare/check",
            json={"citizen_id": citizen_id, "scheme_code": "RATION_BPL"},
            headers=headers,
        )
        assert welfare_res.status_code == 200
        assert welfare_res.json()["recommendation"] == "AUTO_APPROVED"

        # 6. Check Scholarship Scheme (POST_MATRIC_MERIT) -> reuses SAME vaulted Income + Aadhaar + Marksheet
        scholarship_res = await client.post(
            "/api/v1/scholarships/check",
            json={"citizen_id": citizen_id, "scheme_code": "POST_MATRIC_MERIT"},
            headers=headers,
        )
        assert scholarship_res.status_code == 200
        assert scholarship_res.json()["recommendation"] == "AUTO_APPROVED"
