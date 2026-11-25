import json
from pathlib import Path
import pytest
from httpx import AsyncClient, ASGITransport

from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app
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

    # Reject integer out of range
    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, -1)
    assert exc.value.field == "employee_count"
    assert "at least 0" in exc.value.message

    with pytest.raises(UserInputValidationError) as exc:
        validate_field_input(int_spec, 501)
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
    assert result["status"] == "AUTO_APPROVED"


@pytest.mark.asyncio
async def test_shop_check_endpoint_validation_error_422() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Invalid employee count > 500
        res = await client.post(
            "/api/v1/shop/check",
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

        # Invalid commercial_zone
        res2 = await client.post(
            "/api/v1/shop/check",
            headers={"X-Citizen-Token": kavitha_token},
            json={
                "citizen_id": 4,
                "scheme_code": "MSME_RETAIL_SHOP",
                "extra_inputs": {"employee_count": 10, "commercial_zone": "invalid_zone"},
            },
        )
        assert res2.status_code == 422
        assert res2.json().get("field") == "commercial_zone"

        # Direct evaluation of invalid shop_name when not in vault
        with pytest.raises(UserInputValidationError) as exc:
            evaluate_eligibility(
                scheme_code="MSME_RETAIL_SHOP",
                vault_profile={},
                verified_doc_types=[],
                extra_inputs={"shop_name": "A"},
            )
        assert exc.value.field == "shop_name"


@pytest.mark.asyncio
async def test_kavitha_murugan_shop_auto_approval_and_application() -> None:
    await seed_database()
    kavitha_token = generate_citizen_token(citizen_id=4)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Check eligibility for FOOD_STALL_PERMIT
        check_res = await client.post(
            "/api/v1/shop/check",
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
        assert check_data["passed"] is True
        assert check_data["recommendation"] == "AUTO_APPROVED"
        assert check_data["status"] == "AUTO_APPROVED"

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
                },
            },
        )
        assert sub_res.status_code == 201
        sub_data = sub_res.json()
        assert sub_data["status"] == "AUTO_APPROVED"
        assert sub_data["domain"] == "shop"
        assert sub_data["decided_at"] is not None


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

        # 2. Assist chat interaction for shop schemes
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
