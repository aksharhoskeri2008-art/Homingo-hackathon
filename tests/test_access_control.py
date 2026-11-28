import logging
import httpx
import pytest

from app.core.config import get_settings
from app.core.logging import RedactingFormatter
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app

settings = get_settings()


@pytest.mark.asyncio
async def test_auth_login_and_token_issuance() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Login with invalid OTP -> 401
        res_bad_otp = await client.post(
            "/api/v1/auth/login",
            json={"phone": "9876543210", "otp": "000000"},
        )
        assert res_bad_otp.status_code == 401

        # 2. Login with unknown phone -> 401 (same 401 as wrong OTP to prevent enumeration)
        res_unknown_phone = await client.post(
            "/api/v1/auth/login",
            json={"phone": "9999999999", "otp": "123456"},
        )
        assert res_unknown_phone.status_code == 401
        assert res_unknown_phone.json()["detail"] == res_bad_otp.json()["detail"]

        # 3. Successful login with demo OTP -> 200 with token
        res_login = await client.post(
            "/api/v1/auth/login",
            json={"phone": "9876543210", "otp": "123456"},
        )
        assert res_login.status_code == 200
        data = res_login.json()
        assert "token" in data
        assert data["citizen_id"] == 1


@pytest.mark.asyncio
async def test_citizen_token_required_and_401() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Missing X-Citizen-Token -> 401
        res_no_token = await client.get("/api/v1/citizens/1/vault")
        assert res_no_token.status_code == 401
        assert "Missing" in res_no_token.json()["detail"]

        # Invalid/tampered X-Citizen-Token -> 401
        res_bad_token = await client.get(
            "/api/v1/citizens/1/vault",
            headers={"X-Citizen-Token": "tampered_fake_token_value"},
        )
        assert res_bad_token.status_code == 401
        assert "Invalid" in res_bad_token.json()["detail"]


@pytest.mark.asyncio
async def test_citizen_can_only_access_own_vault_403() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Token issued for Citizen 1
        token_c1 = generate_citizen_token(1)

        # Citizen 1 tries to read Citizen 2's vault -> 403 Forbidden
        res_forbidden = await client.get(
            "/api/v1/citizens/2/vault",
            headers={"X-Citizen-Token": token_c1},
        )
        assert res_forbidden.status_code == 403
        assert "Forbidden" in res_forbidden.json()["detail"]

        # Citizen 1 reading own vault -> 200 OK
        res_ok = await client.get(
            "/api/v1/citizens/1/vault",
            headers={"X-Citizen-Token": token_c1},
        )
        assert res_ok.status_code == 200
        assert res_ok.json()["citizen"]["id"] == 1


@pytest.mark.asyncio
async def test_officer_api_key_access_control() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Missing X-Officer-Key -> 401
        res_no_key = await client.get("/api/v1/officer/applications")
        assert res_no_key.status_code == 401

        # 2. Invalid X-Officer-Key -> 403
        res_bad_key = await client.get(
            "/api/v1/officer/applications",
            headers={"X-Officer-Key": "unauthorized-key"},
        )
        assert res_bad_key.status_code == 403
        assert "Forbidden" in res_bad_key.json()["detail"]

        # 3. Valid X-Officer-Key -> 200
        res_valid = await client.get(
            "/api/v1/officer/applications",
            headers={"X-Officer-Key": settings.OFFICER_API_KEY},
        )
        assert res_valid.status_code == 200
        apps_data = res_valid.json()
        apps_list = apps_data["items"] if isinstance(apps_data, dict) else apps_data
        assert isinstance(apps_list, list)


@pytest.mark.asyncio
async def test_consent_record_required_before_document_sharing() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create a new citizen without pre-seeded consent
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "New Citizen",
                "phone": "9911223344",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)

        # Checking welfare scheme without consent -> 403 Forbidden
        res_no_consent = await client.post(
            "/api/v1/welfare/check",
            json={"citizen_id": cid, "scheme_code": "RATION_BPL"},
            headers={"X-Citizen-Token": token},
        )
        assert res_no_consent.status_code == 403
        assert "Consent required" in res_no_consent.json()["detail"]

        # Grant consent via API
        res_grant = await client.post(
            f"/api/v1/citizens/{cid}/consent",
            json={"purpose": "welfare"},
            headers={"X-Citizen-Token": token},
        )
        assert res_grant.status_code == 201

        # Checking scheme again with consent granted -> 200 (evaluates eligibility)
        res_with_consent = await client.post(
            "/api/v1/welfare/check",
            json={"citizen_id": cid, "scheme_code": "RATION_BPL"},
            headers={"X-Citizen-Token": token},
        )
        assert res_with_consent.status_code == 200


@pytest.mark.asyncio
async def test_pii_masking_in_api_response() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Test Citizen",
                "phone": "9900112233",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        assert res.status_code == 201
        data = res.json()
        # Phone must be masked, e.g. 99XXXXXX33
        assert data["phone"] == "99XXXXXX33"
        assert "001122" not in data["phone"]


def test_logging_redacts_pii_and_keys() -> None:
    formatter = RedactingFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg=f"Processing phone 9876543210 with aadhaar 1234-5678-9012 and secret {settings.OFFICER_API_KEY}",
        args=(),
        exc_info=None,
    )
    formatted = formatter.format(record)
    assert "9876543210" not in formatted
    assert "XXXXXX3210" in formatted
    assert "1234-5678-9012" not in formatted
    assert "XXXX-XXXX-9012" in formatted
    assert settings.OFFICER_API_KEY not in formatted
    assert "[REDACTED_SECRET]" in formatted
