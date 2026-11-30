"""Tests for citizen OTP authentication endpoints (/auth/otp/request and /auth/otp/verify)

and backward compatibility with /auth/login.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from app.core.rate_limit import global_rate_limiter
from app.main import app


@pytest.fixture(autouse=True)
def reset_rate_limits():
    """Reset rate limits before and after every test."""
    global_rate_limiter.set_time_func(None)
    global_rate_limiter.reset()
    yield
    global_rate_limiter.set_time_func(None)
    global_rate_limiter.reset()


def test_otp_request_registered_and_unregistered_identical_response():
    """Verify POST /api/v1/auth/otp/request returns 200 {"status": "sent"}

    identically for registered and unregistered phones (no account enumeration).
    """
    client = TestClient(app)

    # Registered phone (Aarav Gowda seeded in test DB)
    res_reg = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "9876543210"},
    )
    assert res_reg.status_code == 200
    assert res_reg.json() == {"status": "sent"}

    # Unregistered phone
    res_unreg = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "9999999999"},
    )
    assert res_unreg.status_code == 200
    assert res_unreg.json() == {"status": "sent"}

    # Assert bodies and status are identical
    assert res_reg.json() == res_unreg.json()


def test_otp_request_validation():
    """Verify phone validation rejects invalid formats with 422."""
    client = TestClient(app)

    invalid_phones = [
        "",
        "123",
        "1234567890",  # does not start with 6-9
        "abcdefghij",
        "987654321",  # 9 digits
        "98765432100",  # 11 digits without +91
    ]

    for i, p in enumerate(invalid_phones):
        res = client.post(
            "/api/v1/auth/otp/request",
            json={"phone": p},
            headers={"X-Forwarded-For": f"192.168.1.{i+1}"},
        )
        assert res.status_code == 422, f"Expected 422 for phone='{p}', got {res.status_code}"


def test_otp_verify_success_returns_metadata():
    """Verify POST /api/v1/auth/otp/verify returns token and citizen metadata."""
    client = TestClient(app)

    res = client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": "9876543210", "otp": "123456"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token"]
    assert data["citizen_id"] == 1
    assert data["token_type"] == "bearer"
    assert data["name"] == "Aarav Gowda"
    assert data["phone"] == "9876543210"
    assert data["preferred_lang"] in ["kn", "kn-IN", "en", "hi"]
    assert "expires_at" in data
    assert data["expires_at"] is not None


def test_otp_verify_invalid_otp_returns_401():
    """Verify invalid OTP returns generic 401."""
    client = TestClient(app)

    res = client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": "9876543210", "otp": "000000"},
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid phone number or OTP"


def test_otp_verify_unregistered_phone_returns_401():
    """Verify unknown phone returns identical 401 without leaking phone status."""
    client = TestClient(app)

    res = client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": "9999999999", "otp": "123456"},
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid phone number or OTP"


def test_otp_verify_phone_lockout():
    """Verify 5 failed attempts lock the phone number for 5 minutes (429 + Retry-After)."""
    client = TestClient(app)
    phone = "9876543210"

    # 5 failed attempts
    for _ in range(5):
        res = client.post(
            "/api/v1/auth/otp/verify",
            json={"phone": phone, "otp": "000000"},
        )
        assert res.status_code == 401

    # 6th attempt should be locked out
    res_locked = client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": phone, "otp": "123456"},  # Even with correct OTP
    )
    assert res_locked.status_code == 429
    assert "Retry-After" in res_locked.headers
    assert int(res_locked.headers["Retry-After"]) > 0


def test_otp_request_phone_rate_limit():
    """Verify per-phone rate limit triggers 429 on the 6th request within 10 minutes."""
    client = TestClient(app)
    phone = "9876543212"

    for i in range(5):
        res = client.post(
            "/api/v1/auth/otp/request",
            json={"phone": phone},
            headers={"X-Forwarded-For": f"10.0.0.{i+1}"},  # vary IP so IP limit isn't hit first
        )
        assert res.status_code == 200

    # 6th request for same phone exceeds limit of 5 per 600s
    res_limited = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert res_limited.status_code == 429
    assert "Retry-After" in res_limited.headers


def test_legacy_auth_login_alias_still_works():
    """Verify POST /api/v1/auth/login works identically as an alias."""
    client = TestClient(app)

    res = client.post(
        "/api/v1/auth/login",
        json={"phone": "9876543210", "otp": "123456"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token"]
    assert data["citizen_id"] == 1
    assert data["name"] == "Aarav Gowda"
    assert data["phone"] == "9876543210"
    assert "expires_at" in data


def test_successful_logins_do_not_trigger_failure_limit():
    """Verify that multiple successful logins from the same IP do not trigger the 5-per-minute failure limit."""
    client = TestClient(app)

    # Perform 8 successful logins from the same IP across different personas
    phones = [
        "9876543210",  # Aarav
        "9876543211",  # Sunita
        "9876543212",  # Kavitha
        "9876543213",  # David
        "9876543214",  # Rajesh
        "9876543215",  # Priya
        "9876543216",  # Mohammed
        "9876543217",  # Anita
    ]

    for p in phones:
        res = client.post("/api/v1/auth/login", json={"phone": p, "otp": "123456"})
        assert res.status_code == 200, f"Expected 200 for {p}, got {res.status_code}: {res.text}"

    # All 8 succeeded without triggering 429 on the 6th attempt


def test_five_wrong_attempts_lock_ip_and_phone():
    """Verify that 5 failed attempts from an IP lock the IP and phone for subsequent attempts."""
    client = TestClient(app)
    target_phone = "9876543299"

    for _ in range(5):
        res = client.post("/api/v1/auth/login", json={"phone": target_phone, "otp": "000000"})
        assert res.status_code == 401

    # 6th attempt is locked out with 429 and Retry-After
    res_6th = client.post("/api/v1/auth/login", json={"phone": target_phone, "otp": "000000"})
    assert res_6th.status_code == 429
    assert res_6th.json().get("error", {}).get("code") == "RATE_LIMITED"
    assert "Retry-After" in res_6th.headers


def test_legitimate_login_during_and_after_ip_failure_lockout():
    """Documented behavior:

    When 5 failed attempts occur from an IP address, the IP failure limit (lockout) becomes
    active for that IP. During this active IP failure lockout, ANY login attempt from that IP
    (even with correct credentials for another valid citizen phone) is rejected with 429 Too Many Requests.
    However, a legitimate login for that other citizen phone from a different, unaffected IP address
    succeeds with 200 OK because only the attacker's IP is locked out. Once the IP lockout window
    expires, legitimate logins from the original IP also succeed.
    """
    from unittest.mock import patch
    from app.core.config import get_settings

    settings = get_settings()
    sim_time = 2000.0
    global_rate_limiter.set_time_func(lambda: sim_time)

    with patch.object(settings, "TRUST_PROXY", True):
        client = TestClient(app)
        attacker_ip = "192.168.1.100"
        other_ip = "192.168.1.200"
        victim_phone = "9876543299"
        legit_phone = "9876543210"

        # 1. Attacker makes 5 failed attempts from attacker_ip
        for _ in range(5):
            res = client.post(
                "/api/v1/auth/login",
                json={"phone": victim_phone, "otp": "000000"},
                headers={"X-Forwarded-For": attacker_ip},
            )
            assert res.status_code == 401

        # 2. While IP lockout is ACTIVE: legitimate login from the locked IP fails with 429
        res_locked_ip = client.post(
            "/api/v1/auth/login",
            json={"phone": legit_phone, "otp": "123456"},
            headers={"X-Forwarded-For": attacker_ip},
        )
        assert res_locked_ip.status_code == 429
        assert "Retry-After" in res_locked_ip.headers

        # 3. Legitimate login from ANOTHER, unaffected IP succeeds with 200 OK
        res_other_ip = client.post(
            "/api/v1/auth/login",
            json={"phone": legit_phone, "otp": "123456"},
            headers={"X-Forwarded-For": other_ip},
        )
        assert res_other_ip.status_code == 200
        assert res_other_ip.json()["token"]

        # 4. Advance clock by 65 seconds so attacker_ip lockout expires
        sim_time += 65.0

        # 5. Now legitimate login from original IP succeeds with 200 OK
        res_recovered = client.post(
            "/api/v1/auth/login",
            json={"phone": legit_phone, "otp": "123456"},
            headers={"X-Forwarded-For": attacker_ip},
        )
        assert res_recovered.status_code == 200


def test_successful_logins_generous_caps():
    """Verify separate generous caps for successful logins (30/min per IP, 10/min per phone)."""
    from unittest.mock import patch
    from app.core.config import get_settings

    settings = get_settings()
    sim_time = 5000.0
    global_rate_limiter.set_time_func(lambda: sim_time)

    with patch.object(settings, "TRUST_PROXY", True):
        client = TestClient(app)
        ip = "192.168.1.55"
        phone = "9876543210"

        # 10 successful logins for this phone in 60s
        for _ in range(10):
            res = client.post(
                "/api/v1/auth/login",
                json={"phone": phone, "otp": "123456"},
                headers={"X-Forwarded-For": ip},
            )
            assert res.status_code == 200

        # 11th login for the same phone triggers phone generous cap (10/min)
        res_11th = client.post(
            "/api/v1/auth/login",
            json={"phone": phone, "otp": "123456"},
            headers={"X-Forwarded-For": ip},
        )
        assert res_11th.status_code == 429
        assert "Retry-After" in res_11th.headers

        # But another phone from the same IP can still login (since IP cap is 30)
        res_diff_phone = client.post(
            "/api/v1/auth/login",
            json={"phone": "9876543211", "otp": "123456"},
            headers={"X-Forwarded-For": ip},
        )
        assert res_diff_phone.status_code == 200


def test_demo_personas_pass_after_lockout_with_injectable_clock():
    """Integration test: persona section passes after the lockout test when clock advances past window."""
    sim_time = 10000.0
    global_rate_limiter.set_time_func(lambda: sim_time)

    client = TestClient(app)

    # 1. Trigger lockout test (5 wrong attempts -> 6th is 429)
    lockout_phone = "9876543299"
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"phone": lockout_phone, "otp": "000000"})
    r_6th = client.post("/api/v1/auth/login", json={"phone": lockout_phone, "otp": "000000"})
    assert r_6th.status_code == 429

    # 2. Advance clock past the 60-second window
    sim_time += 61.0

    # 3. Run the 5 new personas section
    personas = [
        ("Priya Reddy", "9876543215", "scholarship", "/api/v1/scholarships/check", "POST_MATRIC_MERIT", "AUTO_APPROVED"),
        ("Mohammed Irfan", "9876543216", "welfare", "/api/v1/welfare/check", "PENSION_SENIOR", "AUTO_APPROVED"),
        ("Anita Desai", "9876543217", "welfare", "/api/v1/welfare/check", "RATION_BPL", "MISSING_DOCS"),
        ("Suresh Babu", "9876543218", "welfare", "/api/v1/welfare/check", "RATION_BPL", "OFFICER_REVIEW"),
        ("Fatima Begum", "9876543219", "welfare", "/api/v1/welfare/check", "RATION_BPL", "MISSING_DOCS"),
    ]

    for p_name, p_phone, p_domain, p_check_endpoint, p_scheme, p_expected_status in personas:
        r_login = client.post("/api/v1/auth/login", json={"phone": p_phone, "otp": "123456"})
        assert r_login.status_code == 200, f"Failed login for {p_name}: {r_login.text}"
        cid = r_login.json()["citizen_id"]
        token = r_login.json()["token"]
        headers = {"X-Citizen-Token": token}

        r_consent = client.post(f"/api/v1/citizens/{cid}/consent", headers=headers, json={"purpose": p_domain})
        assert r_consent.status_code in (200, 201)

        r_check = client.post(p_check_endpoint, headers=headers, json={"citizen_id": cid, "scheme_code": p_scheme})
        assert r_check.status_code == 200
        assert r_check.json()["status"] == p_expected_status

