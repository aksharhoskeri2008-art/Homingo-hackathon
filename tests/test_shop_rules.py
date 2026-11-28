import json
from pathlib import Path
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import func, select

from app.core.security import generate_citizen_token
from app.db.session import async_session_maker
from app.db.seed import seed_database
from app.main import app
from app.models.entities import Application
from app.schemas.vault_fields import ALL_CANONICAL_FIELDS
from app.services.rule_engine import (
    UserInputValidationError,
    evaluate_eligibility,
    validate_field_input,
)


def test_shop_rules_structure_and_top_level_note() -> None:
    rules_file = Path(__file__).resolve().parent.parent / "app" / "rules" / "shop_rules.json"
    assert rules_file.exists(), "app/rules/shop_rules.json does not exist"

    with open(rules_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert "note" in data, "shop_rules.json must contain a top-level 'note'"
    assert "demo" in data["note"].lower(), "note must mention demo values"

    schemes = data.get("schemes", [])
    assert len(schemes) == 2, "Expected 2 schemes in shop_rules.json"

    scheme_codes = {s["code"] for s in schemes}
    assert scheme_codes == {"MSME_RETAIL_SHOP", "FOOD_STALL_PERMIT"}

    for scheme in schemes:
        assert scheme["domain"] == "shop"
        assert set(scheme["required_docs"]) == {"aadhaar", "shop_lease"}
        user_inputs = scheme.get("user_inputs", [])
        assert len(user_inputs) >= 3

        ui_fields = {u["field"]: u for u in user_inputs}
        assert "shop_name" in ui_fields
        assert ui_fields["shop_name"]["type"] == "string"
        assert ui_fields["shop_name"]["min_length"] == 2
        assert ui_fields["shop_name"]["max_length"] == 80
        assert ui_fields["shop_name"]["prompt_key"] == "shop.prompt_shop_name"

        assert "employee_count" in ui_fields
        assert ui_fields["employee_count"]["type"] == "integer"
        assert ui_fields["employee_count"]["min"] == 0
        assert ui_fields["employee_count"]["max"] == 500
        assert ui_fields["employee_count"]["prompt_key"] == "shop.prompt_employee_count"

        assert "commercial_zone" in ui_fields
        assert ui_fields["commercial_zone"]["type"] == "boolean"
        assert ui_fields["commercial_zone"]["prompt_key"] == "shop.prompt_commercial_zone"

        for criterion in scheme.get("criteria", []):
            field = criterion.get("field")
            assert field in ALL_CANONICAL_FIELDS
            if field in ("employee_count", "commercial_zone"):
                assert criterion.get("source") == "self_declared"


def test_validate_field_input_units() -> None:
    int_spec = {"field": "employee_count", "type": "integer", "min": 0, "max": 500}
    str_spec = {"field": "shop_name", "type": "string", "min_length": 2, "max_length": 80}
    bool_spec = {"field": "commercial_zone", "type": "boolean"}
    enum_spec = {"field": "zone_type", "type": "enum", "allowed": ["A", "B"]}

    # Valid values
    assert validate_field_input(int_spec, 10) == 10
    assert validate_field_input(int_spec, "25") == 25
    assert validate_field_input(str_spec, "Corner Store") == "Corner Store"
    assert validate_field_input(bool_spec, True) is True
    assert validate_field_input(bool_spec, "true") is True
    assert validate_field_input(bool_spec, "false") is False
    assert validate_field_input(enum_spec, "A") == "A"

    # Reject booleans as integers
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, True)
    assert exc.value.field == "employee_count"

    # Reject invalid employee_count values: -1, "lots", 10000 naming the field
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, -1)
    assert exc.value.field == "employee_count"
    assert "at least 0" in exc.value.message

    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, "lots")
    assert exc.value.field == "employee_count"
    assert "must be an integer" in exc.value.message

    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, 10000)
    assert exc.value.field == "employee_count"
    assert "at most 500" in exc.value.message

    # Reject string length
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(str_spec, "X")
    assert exc.value.field == "shop_name"

    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(str_spec, "A" * 81)
    assert exc.value.field == "shop_name"

    # Reject invalid boolean
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(bool_spec, "maybe")
    assert exc.value.field == "commercial_zone"

    # Reject invalid enum
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(enum_spec, "C")
    assert exc.value.field == "zone_type"


def test_vault_area_sqft_cannot_be_overridden_by_extra_inputs() -> None:
    vault_profile = {
        "area_sqft": 350,
        "shop_name": "Murugan General Store",
        "dob": "1985-11-04",
    }
    vault_docs = [
        {"id": 1, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"dob": "1985-11-04"}},
        {"id": 2, "doc_type": "shop_lease", "confidence": 0.95, "extracted_data": {"area_sqft": 350}},
    ]

    # Malicious or accidental attempt to override area_sqft to an ineligible 99,999 sqft
    result = evaluate_eligibility(
        scheme_code="MSME_RETAIL_SHOP",
        vault_profile=vault_profile,
        verified_doc_types=["aadhaar", "shop_lease"],
        extra_inputs={
            "area_sqft": 99999,
            "employee_count": 5,
            "commercial_zone": True,
            "shop_name": "Murugan General Store",
        },
        vault_documents=vault_docs,
    )

    # area_sqft must be ignored and present in ignored_inputs
    assert "area_sqft" in result["ignored_inputs"]
    # Evaluated area_sqft criterion must reflect verified vault value (350), NOT 99999
    area_crit = next(c for c in result["criteria_results"] if c["field"] == "area_sqft")
    assert area_crit["actual"] == 350
    assert area_crit["passed"] is True

    # With self-declared fields (employee_count, commercial_zone), status must be OFFICER_REVIEW, never AUTO_APPROVED
    assert result["status"] == "OFFICER_REVIEW"
    assert result["recommendation"] == "OFFICER_REVIEW"
    assert "employee_count" in result["self_declared_fields"]
    assert "commercial_zone" in result["self_declared_fields"]
    assert "employee_count" in result["explanation"]
    assert "commercial_zone" in result["explanation"]


def test_needs_input_evaluation_status() -> None:
    vault_profile = {
        "area_sqft": 350,
        "shop_name": "Murugan General Store",
        "dob": "1985-11-04",
    }
    vault_docs = [
        {"id": 1, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"dob": "1985-11-04"}},
        {"id": 2, "doc_type": "shop_lease", "confidence": 0.95, "extracted_data": {"area_sqft": 350}},
    ]

    # Required inputs employee_count and commercial_zone are missing
    result = evaluate_eligibility(
        scheme_code="MSME_RETAIL_SHOP",
        vault_profile=vault_profile,
        verified_doc_types=["aadhaar", "shop_lease"],
        extra_inputs={},
        vault_documents=vault_docs,
    )

    assert result["status"] == "NEEDS_INPUT"
    assert result["recommendation"] == "NEEDS_INPUT"
    assert "employee_count" in result["missing_inputs"]
    assert "commercial_zone" in result["missing_inputs"]


def test_missing_docs_evaluated_before_needs_input() -> None:
    # Citizen with Aadhaar only (missing shop_lease) and no extra_inputs
    result = evaluate_eligibility(
        scheme_code="MSME_RETAIL_SHOP",
        vault_profile={"dob": "1990-05-15"},
        verified_doc_types=["aadhaar"],
        extra_inputs={},
        vault_documents=[{"id": 1, "doc_type": "aadhaar", "confidence": 0.98, "extracted_data": {"dob": "1990-05-15"}}],
    )

    # MISSING_DOCS must come first!
    assert result["status"] == "MISSING_DOCS"
    assert result["recommendation"] == "MISSING_DOCS"
    assert "shop_lease" in result["missing_docs"]


@pytest.mark.asyncio
async def test_shop_check_endpoint_validation_error_422() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Invalid employee count > 500
        res = await client.post(
            "/api/v1/shops/check",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "MSME_RETAIL_SHOP",
                "extra_inputs": {"employee_count": 999, "commercial_zone": True, "shop_name": "Store"},
            },
        )
        assert res.status_code == 422
        data = res.json()
        assert data.get("field") == "employee_count"

        # Invalid employee count: -1
        res_neg = await client.post(
            "/api/v1/shops/check",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "MSME_RETAIL_SHOP",
                "extra_inputs": {"employee_count": -1, "commercial_zone": True, "shop_name": "Store"},
            },
        )
        assert res_neg.status_code == 422
        assert res_neg.json().get("field") == "employee_count"

        # Invalid commercial_zone
        res2 = await client.post(
            "/api/v1/shops/check",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "MSME_RETAIL_SHOP",
                "extra_inputs": {"employee_count": 10, "commercial_zone": "invalid_zone"},
            },
        )
        assert res2.status_code == 422
        assert res2.json().get("field") == "commercial_zone"


@pytest.mark.asyncio
async def test_canonical_and_deprecated_routes_parity_and_openapi() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "citizen_id": 4,
            "scheme_code": "FOOD_STALL_PERMIT",
            "extra_inputs": {
                "employee_count": 4,
                "commercial_zone": True,
                "shop_name": "Kavitha Quick Bites",
            },
        }
        res_canonical = await client.post("/api/v1/shops/check", headers={"X-Citizen-Token": kavitha_token}, json=payload)
        res_deprecated = await client.post("/api/v1/shop/check", headers={"X-Citizen-Token": kavitha_token}, json=payload)

        assert res_canonical.status_code == 200
        assert res_deprecated.status_code == 200
        assert res_canonical.json() == res_deprecated.json()

        # Check OpenAPI schema: canonical present, deprecated hidden
        openapi_res = await client.get("/openapi.json")
        assert openapi_res.status_code == 200
        openapi = openapi_res.json()
        assert "/api/v1/shops/check" in openapi["paths"]
        assert "/api/v1/shop/check" not in openapi["paths"]


@pytest.mark.asyncio
async def test_incomplete_application_returns_422_and_creates_no_row() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    async with async_session_maker() as session:
        count_before = (await session.execute(select(func.count(Application.id)))).scalar_one()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Submit application missing required user_inputs (form_data={})
        res = await client.post(
            "/api/v1/applications",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "MSME_RETAIL_SHOP",
                "domain": "shop",
                "form_data": {},
            },
        )
        assert res.status_code == 422
        data = res.json()
        missing_fields = data.get("missing_inputs", [])
        assert "employee_count" in missing_fields or "commercial_zone" in missing_fields

    # Verify NO database row was created
    async with async_session_maker() as session:
        count_after = (await session.execute(select(func.count(Application.id)))).scalar_one()
    assert count_after == count_before


@pytest.mark.asyncio
async def test_kavitha_murugan_shop_officer_review_and_application() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Check eligibility for FOOD_STALL_PERMIT
        check_res = await client.post(
            "/api/v1/shops/check",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "FOOD_STALL_PERMIT",
                "extra_inputs": {
                    "employee_count": 4,
                    "commercial_zone": True,
                    "shop_name": "Kavitha Quick Bites",
                },
            },
        )
        assert check_res.status_code == 200
        check_data = check_res.json()
        assert check_data["passed"] is False  # passed is True ONLY for AUTO_APPROVED
        assert check_data["recommendation"] == "OFFICER_REVIEW"
        assert check_data["status"] == "OFFICER_REVIEW"
        assert "employee_count" in check_data["self_declared_fields"]
        assert "commercial_zone" in check_data["self_declared_fields"]
        assert "employee_count" in check_data["details"]["explanation"]
        assert "commercial_zone" in check_data["details"]["explanation"]

        # 2. Check criteria sources include self_declared
        emp_crit = next(c for c in check_data["details"]["criteria_results"] if c["field"] == "employee_count")
        assert emp_crit["source"] == "self_declared"
        assert emp_crit["passed"] is True

        # 3. Submit application
        sub_res = await client.post(
            "/api/v1/applications",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "FOOD_STALL_PERMIT",
                "domain": "shop",
                "form_data": {
                    "employee_count": 4,
                    "commercial_zone": True,
                    "shop_name": "Kavitha Quick Bites",
                    "unrelated_field": "injected_val",
                },
            },
        )
        assert sub_res.status_code == 201
        sub_data = sub_res.json()
        assert sub_data["status"] == "OFFICER_REVIEW"
        assert sub_data["domain"] == "shop"
        assert sub_data["decided_at"] is None  # Only AUTO_APPROVED sets decided_at immediately
        # Only validated user_inputs are stored in form_data
        assert "unrelated_field" not in sub_data["form_data"]
        assert sub_data["form_data"]["employee_count"] == 4
        assert sub_data["form_data"]["commercial_zone"] is True
        assert sub_data["form_data"]["shop_name"] == "Kavitha Quick Bites"

        # 4. Officer application detail shows self-declared criteria separately
        ref_no = sub_data["ref_no"]
        from app.core.config import get_settings
        settings = get_settings()
        officer_res = await client.get(
            f"/api/v1/officer/applications/{ref_no}",
            headers={"X-Officer-Key": settings.OFFICER_API_KEY},
        )
        assert officer_res.status_code == 200
        off_data = officer_res.json()
        assert len(off_data["self_declared_criteria"]) == 2
        sd_fields = {c["field"] for c in off_data["self_declared_criteria"]}
        assert sd_fields == {"employee_count", "commercial_zone"}
        assert len(off_data["document_verified_criteria"]) >= 1


@pytest.mark.asyncio
async def test_shop_schemes_listing_and_assist_integration() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Listing with domain filter
        schemes_res = await client.get("/api/v1/schemes?domain=shop")
        assert schemes_res.status_code == 200
        shop_schemes = schemes_res.json()
        assert len(shop_schemes) == 2
        assert {s["code"] for s in shop_schemes} == {"MSME_RETAIL_SHOP", "FOOD_STALL_PERMIT"}

        # 2. Assist chat interaction for listing shop schemes
        chat_res = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "message": "List available shop schemes",
                "lang": "en",
            },
        )
        assert chat_res.status_code == 200
        chat_data = chat_res.json()
        assert "MSME_RETAIL_SHOP" in chat_data["reply"] or "FOOD_STALL_PERMIT" in chat_data["reply"]


@pytest.mark.asyncio
async def test_assist_shop_guided_collection_success_flow() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Turn 1: Start shop application
        # Kavitha has aadhaar and shop_lease (area_sqft=350, shop_name="Murugan General Store") in vault.
        # Required user_inputs: shop_name, employee_count, commercial_zone.
        # Since shop_name is in vault, first missing input is employee_count.
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "I want to apply for a shop licence", "lang": "en"},
        )
        assert res1.status_code == 200
        data1 = res1.json()
        assert "employee" in data1["reply"].lower()
        sess_id = data1["session_id"]

        # Turn 2: Provide employee count
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "5", "lang": "en", "session_id": sess_id},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert "commercial" in data2["reply"].lower()

        # Turn 3: Provide commercial zone (boolean) -> triggers readback summary
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "yes", "lang": "en", "session_id": sess_id},
        )
        assert res3.status_code == 200
        data3 = res3.json()
        assert "confirm" in data3["reply"].lower()
        assert "5" in data3["reply"]

        # Turn 4: Explicit confirmation "yes" -> creates application
        res4 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "yes", "lang": "en", "session_id": sess_id},
        )
        assert res4.status_code == 200
        data4 = res4.json()
        assert data4["application_ref"] is not None
        ref_no = data4["application_ref"]

        # Verify application in database
        async with async_session_maker() as session:
            stmt = select(Application).where(Application.ref_no == ref_no)
            app_obj = (await session.execute(stmt)).scalar_one_or_none()
            assert app_obj is not None
            assert app_obj.status == "OFFICER_REVIEW"
            assert app_obj.domain == "shop"
            assert app_obj.form_data["employee_count"] == 5
            assert app_obj.form_data["commercial_zone"] is True


@pytest.mark.asyncio
async def test_assist_shop_collection_retries_and_abort() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Start collection
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "shop licence", "lang": "en"},
        )
        assert res1.status_code == 200
        assert "employee" in res1.json()["reply"].lower()
        sess_id = res1.json()["session_id"]

        # Attempt 1: Invalid answer "lots" -> retry 1
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "lots", "lang": "en", "session_id": sess_id},
        )
        assert res2.status_code == 200
        assert "not valid" in res2.json()["reply"].lower()

        # Attempt 2: Invalid answer "-1" -> retry 2
        res3 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "-1", "lang": "en", "session_id": sess_id},
        )
        assert res3.status_code == 200
        assert "not valid" in res3.json()["reply"].lower()

        # Attempt 3: Invalid answer "10000" -> aborts collection!
        res4 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "10000", "lang": "en", "session_id": sess_id},
        )
        assert res4.status_code == 200
        assert "cancelled and nothing was submitted" in res4.json()["reply"].lower()


@pytest.mark.asyncio
async def test_assist_shop_cancel_and_intent_switch() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Start collection then cancel
        res1 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "shop licence", "lang": "en"},
        )
        sess_id1 = res1.json()["session_id"]
        res_cancel = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "cancel", "lang": "en", "session_id": sess_id1},
        )
        assert res_cancel.status_code == 200
        assert "cancelled and nothing was submitted" in res_cancel.json()["reply"].lower()

        # Start collection then switch intent to vault
        res2 = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "trade licence", "lang": "en"},
        )
        sess_id2 = res2.json()["session_id"]
        res_vault = await client.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": kavitha_token},
            json={"citizen_id": 4, "message": "check my vault", "lang": "en", "session_id": sess_id2},
        )
        assert res_vault.status_code == 200
        assert "vault" in res_vault.json()["reply"].lower()


@pytest.mark.asyncio
async def test_welfare_and_scholarship_regression_unchanged() -> None:
    await seed_database()
    aarav_token = generate_citizen_token(citizen_id=1)
    sunita_token = generate_citizen_token(citizen_id=2)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Aarav Gowda (ID 1): RATION_BPL auto-approved
        res_aarav = await client.post(
            "/api/v1/welfare/check",
            headers={"X-Citizen-Token": aarav_token},
            json={"citizen_id": 1, "scheme_code": "RATION_BPL"},
        )
        assert res_aarav.status_code == 200
        data_aarav = res_aarav.json()
        assert data_aarav["status"] == "AUTO_APPROVED"
        assert data_aarav["recommendation"] == "AUTO_APPROVED"
        assert data_aarav["passed"] is True
        assert data_aarav["self_declared_fields"] == []

        # Sunita Sharma (ID 2): POST_MATRIC_MERIT missing income doc
        res_sunita = await client.post(
            "/api/v1/scholarships/check",
            headers={"X-Citizen-Token": sunita_token},
            json={"citizen_id": 2, "scheme_code": "POST_MATRIC_MERIT"},
        )
        assert res_sunita.status_code == 200
        data_sunita = res_sunita.json()
        assert data_sunita["status"] == "MISSING_DOCS"
        assert data_sunita["missing_docs"] == ["income"]
