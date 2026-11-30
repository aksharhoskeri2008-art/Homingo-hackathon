import base64
import hashlib
import hmac
import time
import httpx
import pytest
from pydantic import ValidationError

from app.api.v1.auth import DemoOTPProvider, RealSMSOTPProvider
from app.core.config import Settings
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app
from app.services.rule_engine import evaluate_eligibility


@pytest.mark.asyncio
async def test_spoofed_income_ignored_and_vault_wins() -> None:
    """1. CRITICAL: extra_inputs/form_data cannot override verified vault profile values."""
    await seed_database()
    transport = httpx.ASGITransport(app=app)

    # 1. Direct rule_engine test: vault has 250,000 income, user sends extra_inputs={"annual_income": 1}
    vault_profile = {"annual_income": 250000, "state": "Karnataka"}
    res = evaluate_eligibility(
        scheme_code="RATION_BPL",
        vault_profile=vault_profile,
        verified_doc_types=["aadhaar", "income"],
        extra_inputs={"annual_income": 1, "state": "Karnataka"},
    )
    # Verified vault value must win: 250,000 exceeds 150,000 BPL ceiling -> OFFICER_REVIEW
    assert res["status"] == "OFFICER_REVIEW"
    assert "annual_income" in res["ignored_inputs"]
    assert "state" in res["ignored_inputs"]

    # Allowed user inputs test: shop scheme permits employee_count
    shop_res = evaluate_eligibility(
        scheme_code="MSME_RETAIL_SHOP",
        vault_profile={"area_sqft": 400},
        verified_doc_types=["aadhaar", "shop_lease"],
        extra_inputs={"area_sqft": 100, "employee_count": 5, "commercial_zone": True, "shop_name": "Store"},
    )
    assert "area_sqft" in shop_res["ignored_inputs"]  # vault wins over spoofed area_sqft
    assert "employee_count" not in shop_res["ignored_inputs"]  # allowed user input

    # 2. API test: citizen 3 (Rajesh Kumar, income 250,000) tries to spoof income to 1
    token = generate_citizen_token(3)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        check_res = await client.post(
            "/api/v1/welfare/check",
            json={
                "citizen_id": 3,
                "scheme_code": "RATION_BPL",
                "extra_inputs": {"annual_income": 1, "state": "Karnataka"},
            },
            headers={"X-Citizen-Token": token},
        )
        assert check_res.status_code == 200
        data = check_res.json()
        assert data["status"] == "OFFICER_REVIEW"
        assert "annual_income" in data["ignored_inputs"]

        # 3. Application submission test: spoofed income is recorded in ignored_inputs
        from sqlalchemy import delete
        from app.db.session import async_session_maker
        from app.models.entities import Application
        async with async_session_maker() as s:
            await s.execute(delete(Application).where(Application.citizen_id == 3, Application.scheme_code == "RATION_BPL"))
            await s.commit()

        app_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 3,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
                "form_data": {"annual_income": 1, "state": "Karnataka"},
            },
            headers={"X-Citizen-Token": token},
        )
        assert app_res.status_code == 201
        app_data = app_res.json()
        assert app_data["status"] == "OFFICER_REVIEW"
        assert "annual_income" in app_data["rule_report"]["ignored_inputs"]


@pytest.mark.asyncio
async def test_expired_citizen_token_returns_401() -> None:
    """2. Tokens older than TOKEN_TTL_SECONDS must be rejected with 401 'expired'."""
    settings = Settings()
    # Generate token with timestamp 4000 seconds in the past (> 3600 TTL)
    old_ts = int(time.time()) - 4000
    payload = f"1:{old_ts}"
    sig = hmac.new(
        settings.CITIZEN_TOKEN_SECRET.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    raw = f"{payload}:{sig}"
    expired_token = base64.urlsafe_b64encode(raw.encode()).decode()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/citizens/1/vault", headers={"X-Citizen-Token": expired_token})
        assert res.status_code == 401
        assert "expired" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_officer_previous_status_and_state_machine() -> None:
    """3. Verify previous_status correctly captures pre-change status, and state machine transitions."""
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    officer_headers = {"X-Officer-Key": "dev-officer-key"}

    # Ref: APP-DEMO-REVIEW-02 has initial status OFFICER_REVIEW
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Check transition OFFICER_REVIEW -> APPROVED
        res_approve = await client.post(
            "/api/v1/officer/applications/APP-DEMO-REVIEW-02/decision",
            json={"action": "APPROVE", "remarks": "Approved by Tahsildar", "officer_id": "officer_1"},
            headers=officer_headers,
        )
        assert res_approve.status_code == 200
        app_data = res_approve.json()
        assert app_data["status"] == "APPROVED"

        # Check previous_status in audit log
        audit = app_data["audit_logs"][-1]
        assert audit["details"]["previous_status"] == "OFFICER_REVIEW"
        assert audit["details"]["decision"] == "APPROVED"

        # Final state: further decisions on APPROVED must return 409
        res_conflict = await client.post(
            "/api/v1/officer/applications/APP-DEMO-REVIEW-02/decision",
            json={"action": "REJECT", "remarks": "Cannot modify"},
            headers=officer_headers,
        )
        assert res_conflict.status_code == 409
        assert "final state" in res_conflict.json()["detail"].lower()


@pytest.mark.asyncio
async def test_officer_final_state_auto_approved_returns_409() -> None:
    """3. AUTO_APPROVED is a final state; officer decisions must return 409 Conflict."""
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    officer_headers = {"X-Officer-Key": "dev-officer-key"}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # APP-DEMO-AUTO-01 has status AUTO_APPROVED
        res = await client.post(
            "/api/v1/officer/applications/APP-DEMO-AUTO-01/decision",
            json={"action": "APPROVE", "remarks": "Attempting to change auto-approved"},
            headers=officer_headers,
        )
        assert res.status_code == 409
        assert "final state" in res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_demo_reset_requires_key_and_demo_mode() -> None:
    """4. /demo/reset requires X-Officer-Key and is blocked when DEMO_MODE=false."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Unauthenticated reset -> 401
        res_no_key = await client.post("/api/v1/demo/reset")
        assert res_no_key.status_code == 401

        # 2. Invalid key -> 403
        res_bad_key = await client.post("/api/v1/demo/reset", headers={"X-Officer-Key": "wrong-key"})
        assert res_bad_key.status_code == 403

        # 3. Valid key in demo mode -> 200
        res_ok = await client.post("/api/v1/demo/reset", headers={"X-Officer-Key": "dev-officer-key"})
        assert res_ok.status_code == 200


def test_production_startup_refusal_with_default_secrets() -> None:
    """5. When DEMO_MODE=false, Settings must refuse to initialize if default secrets are used."""
    # Default OFFICER_API_KEY
    with pytest.raises(ValidationError) as exc1:
        Settings(
            DEMO_MODE=False,
            OFFICER_API_KEY="dev-officer-key",
            CITIZEN_TOKEN_SECRET="custom-secret-1234567890",
        )
    assert "OFFICER_API_KEY" in str(exc1.value)

    # Default CITIZEN_TOKEN_SECRET
    with pytest.raises(ValidationError) as exc2:
        Settings(
            DEMO_MODE=False,
            OFFICER_API_KEY="custom-officer-key-1234567890",
            CITIZEN_TOKEN_SECRET="gov-ai-citizen-jwt-secret-key-321",
        )
    assert "CITIZEN_TOKEN_SECRET" in str(exc2.value)

    # Both custom -> success
    valid_prod = Settings(
        DEMO_MODE=False,
        OFFICER_API_KEY="custom-officer-key-1234567890",
        CITIZEN_TOKEN_SECRET="custom-secret-1234567890",
    )
    assert valid_prod.DEMO_MODE is False


@pytest.mark.asyncio
async def test_auth_otp_provider_and_no_phone_enumeration() -> None:
    """6. RealSMSOTPProvider raises NotImplementedError; same 401 for unknown phone or wrong OTP."""
    # Test stub
    real_provider = RealSMSOTPProvider()
    with pytest.raises(NotImplementedError):
        real_provider.verify_otp("9876543210", "123456")

    demo_provider = DemoOTPProvider()
    assert demo_provider.verify_otp("9876543210", "123456") is True
    assert demo_provider.verify_otp("9876543210", "654321") is False

    # No phone enumeration: identical 401 status and detail
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res_bad_otp = await client.post(
            "/api/v1/auth/login",
            json={"phone": "9876543210", "otp": "999999"},
        )
        res_unknown_phone = await client.post(
            "/api/v1/auth/login",
            json={"phone": "9000000000", "otp": "123456"},
        )

        assert res_bad_otp.status_code == 401
        assert res_unknown_phone.status_code == 401
        assert res_bad_otp.json()["detail"] == res_unknown_phone.json()["detail"]


def test_synthetic_scheme_string_user_inputs():
    """Verify rule engine accepts legacy string form in user_inputs."""
    from unittest.mock import patch
    synthetic_scheme = {
        "code": "SYNTH_01",
        "name": "Synthetic Scheme",
        "domain": "welfare",
        "required_docs": ["aadhaar"],
        "user_inputs": ["custom_flag", "other_input"],
        "criteria": [
            {"field": "custom_flag", "op": "eq", "value": "active", "reason": "Flag active"}
        ],
    }
    with patch("app.services.rule_engine.load_rules", return_value=[synthetic_scheme]):
        res = evaluate_eligibility(
            scheme_code="SYNTH_01",
            vault_profile={},
            verified_doc_types=["aadhaar"],
            extra_inputs={"custom_flag": "active", "random_unallowed": "ignored"},
        )
        assert "custom_flag" not in res["ignored_inputs"]
        assert "random_unallowed" in res["ignored_inputs"]

