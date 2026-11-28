from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, patch
import uuid

import pytest

from app.db.session import async_session_maker
from app.models.entities import AssistSession, CallSession, CallTurn, Citizen
from app.schemas.health import HealthDepsResponse
from app.services.assist_service import AssistService
from app.services.doc_verifier import extract_document_fields
from app.services.gemini_resilience import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    GeminiResilienceError,
    call_with_resilience,
    classify_gemini_error,
    get_circuit_breaker,
)
from app.services.summary_service import generate_call_summary


class FakeAPIError(Exception):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code
        self.code = status_code


@pytest.fixture(autouse=True)
def reset_breaker():
    get_circuit_breaker().reset()
    yield
    get_circuit_breaker().reset()


@pytest.mark.asyncio
async def test_classify_gemini_errors():
    """Verify error classification into TRANSIENT, AUTH, MODEL_NOT_FOUND, and OTHER."""
    # 503, 429, 500, 504
    assert classify_gemini_error(FakeAPIError("High demand", 503)) == "TRANSIENT"
    assert classify_gemini_error(FakeAPIError("Rate limit exceeded", 429)) == "TRANSIENT"
    assert classify_gemini_error(FakeAPIError("Internal server error", 500)) == "TRANSIENT"
    assert classify_gemini_error(FakeAPIError("Gateway timeout", 504)) == "TRANSIENT"
    assert classify_gemini_error(asyncio.TimeoutError()) == "TRANSIENT"
    assert classify_gemini_error(ConnectionError("Connection reset by peer")) == "TRANSIENT"

    # AUTH
    assert classify_gemini_error(FakeAPIError("API key not valid", 400)) == "AUTH"
    assert classify_gemini_error(FakeAPIError("Unauthorized", 401)) == "AUTH"
    assert classify_gemini_error(FakeAPIError("Permission denied", 403)) == "AUTH"

    # MODEL_NOT_FOUND
    assert classify_gemini_error(FakeAPIError("Model not found", 404)) == "MODEL_NOT_FOUND"

    # OTHER
    assert classify_gemini_error(FakeAPIError("Invalid argument", 422)) == "OTHER"


@pytest.mark.asyncio
async def test_503_retry_then_success():
    """Verify 503 transient error succeeds after one retry."""
    calls = []

    async def fake_call(model: str = "gemini-3.8-flash"):
        calls.append(model)
        if len(calls) == 1:
            raise FakeAPIError("503 UNAVAILABLE: High demand", 503)
        return "success_response"

    sleep_mock = AsyncMock()
    result = await call_with_resilience(
        fake_call,
        purpose="chat",
        sleep_func=sleep_mock,
    )
    assert result == "success_response"
    assert len(calls) == 2
    assert sleep_mock.call_count == 1
    # Check that backoff delay was approx 0.5s + jitter
    delay = sleep_mock.call_args[0][0]
    assert 0.4 <= delay <= 0.8


@pytest.mark.asyncio
async def test_persistent_503_uses_fallback_model(monkeypatch):
    """Verify persistent 503 on primary model falls back to GEMINI_FALLBACK_MODEL."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_MODEL", "primary-flash")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "backup-flash")

    calls = []

    async def fake_call(model: str):
        calls.append(model)
        if model == "primary-flash":
            raise FakeAPIError("503 UNAVAILABLE: Busy", 503)
        elif model == "backup-flash":
            return "fallback_success"
        raise ValueError(f"Unexpected model: {model}")

    sleep_mock = AsyncMock()
    result = await call_with_resilience(
        fake_call,
        purpose="extraction",
        sleep_func=sleep_mock,
    )
    assert result == "fallback_success"
    # Primary tried 3 times (1 initial + 2 retries), then fallback tried once
    assert calls == ["primary-flash", "primary-flash", "primary-flash", "backup-flash"]


@pytest.mark.asyncio
async def test_persistent_503_both_models_fails(monkeypatch):
    """Verify persistent 503 on both models raises GeminiResilienceError."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_MODEL", "primary-flash")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "backup-flash")

    calls = []

    async def fake_call(model: str):
        calls.append(model)
        raise FakeAPIError("503 UNAVAILABLE", 503)

    sleep_mock = AsyncMock()
    with pytest.raises(GeminiResilienceError) as exc_info:
        await call_with_resilience(
            fake_call,
            purpose="summary",
            sleep_func=sleep_mock,
        )

    assert exc_info.value.category == "TRANSIENT"
    assert calls == ["primary-flash", "primary-flash", "primary-flash", "backup-flash"]


@pytest.mark.asyncio
async def test_auth_and_model_not_found_not_retried():
    """Verify 401/400 (auth) and 404 (model not found) are never retried."""
    auth_calls = []

    async def fake_auth_call(model: str = "m"):
        auth_calls.append(model)
        raise FakeAPIError("API_KEY_INVALID: API key not valid", 400)

    sleep_mock = AsyncMock()
    with pytest.raises(GeminiResilienceError) as exc_info:
        await call_with_resilience(fake_auth_call, purpose="chat", sleep_func=sleep_mock)

    assert exc_info.value.category == "AUTH"
    assert len(auth_calls) == 1
    assert sleep_mock.call_count == 0

    not_found_calls = []

    async def fake_404_call(model: str = "m"):
        not_found_calls.append(model)
        raise FakeAPIError("Model not found", 404)

    with pytest.raises(GeminiResilienceError) as exc_info2:
        await call_with_resilience(fake_404_call, purpose="chat", sleep_func=sleep_mock)

    assert exc_info2.value.category == "MODEL_NOT_FOUND"
    assert len(not_found_calls) == 1
    assert sleep_mock.call_count == 0


@pytest.mark.asyncio
async def test_circuit_breaker_opens_and_closes_with_injectable_clock():
    """Verify breaker opens after 3 consecutive failures, skips Gemini, and closes after cool-down."""
    simulated_time = 1000.0

    def fake_clock() -> float:
        return simulated_time

    cb = CircuitBreaker(failure_threshold=3, cool_down_seconds=30.0, time_func=fake_clock)
    assert cb.state == "CLOSED"
    assert cb.allow_request() is True

    # 1st failure
    cb.record_failure("TRANSIENT")
    assert cb.state == "CLOSED"
    assert cb.failure_count == 1

    # 2nd failure
    cb.record_failure("TRANSIENT")
    assert cb.state == "CLOSED"
    assert cb.failure_count == 2

    # 3rd failure -> Breaker OPENS
    cb.record_failure("TRANSIENT")
    assert cb.state == "OPEN"
    assert cb.failure_count == 3
    assert cb.allow_request() is False

    # Immediate call is skipped
    async def dummy_call(m: str = "m"):
        return "ok"

    with pytest.raises(CircuitBreakerOpenError):
        await call_with_resilience(dummy_call, purpose="chat", circuit_breaker=cb)

    # Fast forward clock 20 seconds (still within 30s cool-down)
    simulated_time += 20.0
    assert cb.allow_request() is False

    # Fast forward another 11 seconds (total 31s elapsed)
    simulated_time += 11.0
    # allow_request() transitions to HALF_OPEN and permits 1 probe
    assert cb.allow_request() is True
    assert cb.state == "HALF_OPEN"

    # Successful call restores breaker to CLOSED
    cb.record_success()
    assert cb.state == "CLOSED"
    assert cb.failure_count == 0
    assert cb.allow_request() is True


@pytest.mark.asyncio
async def test_doc_extraction_exhaustion_returns_pending_with_warning(monkeypatch):
    """Verify doc extraction failure in real mode returns status PENDING with required warning."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "real-active-test-key")

    with patch("app.services.doc_verifier.genai.Client") as mock_client_cls:
        mock_instance = mock_client_cls.return_value
        mock_instance.aio.models.generate_content.side_effect = FakeAPIError("503 UNAVAILABLE", 503)

        result = await extract_document_fields(
            file_bytes=b"%PDF-1.4 test",
            mime_type="application/pdf",
            doc_type="income",
            citizen=None,
        )

        assert result["status"] == "PENDING"
        assert result["confidence"] == 0.0
        assert result["fields"] == {}
        assert "automatic reading temporarily unavailable, an officer will verify" in result["warnings"]


@pytest.mark.asyncio
async def test_assist_exhaustion_falls_back_to_deterministic_mode(setup_test_database, monkeypatch):
    """Verify assist service falls back to deterministic mode with mode='fallback' when Gemini fails."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "real-active-test-key")

    service = AssistService()

    async with async_session_maker() as db_session:
        citizen = Citizen(
            phone="9876543299",
            full_name="Resilience Test Citizen",
            pincode="560001",
            preferred_lang="en",
        )
        db_session.add(citizen)
        await db_session.flush()

        sess_id = str(uuid.uuid4())
        session_obj = AssistSession(
            id=sess_id,
            citizen_id=citizen.id,
            history=[],
        )
        db_session.add(session_obj)
        await db_session.commit()

        with patch("app.services.assist_service.call_with_resilience") as mock_call:
            mock_call.side_effect = GeminiResilienceError("Service unavailable", category="TRANSIENT")

            response = await service.process_turn(
                db=db_session,
                citizen=citizen,
                message="List schemes",
                lang="en",
                session_id=session_obj.id,
            )

            assert response["mode"] == "fallback"
            assert "reply" in response
            assert response["session_id"] == session_obj.id


@pytest.mark.asyncio
async def test_summary_exhaustion_falls_back_to_deterministic_summary(monkeypatch):
    """Verify summary service falls back to deterministic summary when Gemini fails."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "real-active-test-key")

    call_session = CallSession(
        id="call-sess-1",
        citizen_id=1,
        channel="voice",
        lang="en",
        status="ENDED",
    )
    turn = CallTurn(
        session_id="call-sess-1",
        role="user",
        text="I want PENSION_SENIOR",
        source="voice_ws",
    )

    with patch("app.services.summary_service.call_with_resilience") as mock_call:
        mock_call.side_effect = GeminiResilienceError("Unavailable", category="TRANSIENT")

        summary = await generate_call_summary(call_session, [turn])
        assert isinstance(summary, dict)
        assert summary["turn_count"] == 1
        assert "PENSION_SENIOR" in summary["schemes_discussed"]


@pytest.mark.asyncio
async def test_no_keys_or_bodies_in_captured_logs(caplog, monkeypatch):
    """Verify API keys and request bodies never leak into log output."""
    test_key = "AIzaSyD-SecretKey123456789012345678"
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", test_key)

    async def leaky_call(m: str = "m"):
        raise FakeAPIError(f"Unauthorized access with key {test_key} on prompt secret citizen data", 401)

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(GeminiResilienceError):
            await call_with_resilience(leaky_call, purpose="chat")

    for record in caplog.records:
        assert test_key not in record.message
        assert test_key not in str(record.args)


def test_health_deps_response_schema():
    """Verify HealthDepsResponse includes gemini_circuit_breaker and GEMINI_FALLBACK_MODEL."""
    deps = HealthDepsResponse(
        mock_voice=True,
        demo_mode=True,
        configured_models={
            "GEMINI_MODEL": "gemini-3.8-flash",
            "GEMINI_FALLBACK_MODEL": "",
            "SARVAM_STT_MODEL": "saaras:v3",
            "SARVAM_TTS_MODEL": "bulbul:v4-flash",
        },
        api_keys_set={
            "GEMINI_API_KEY": False,
            "SARVAM_API_KEY": False,
            "OFFICER_API_KEY": True,
            "CITIZEN_TOKEN_SECRET": True,
        },
        supported_languages=["en", "hi"],
        installed_versions={"sarvamai": "1.0", "google-genai": "1.0"},
        gemini_circuit_breaker=get_circuit_breaker().get_state(),
    )
    data = deps.model_dump()
    assert "gemini_circuit_breaker" in data
    assert "state" in data["gemini_circuit_breaker"]
    assert "failure_count" in data["gemini_circuit_breaker"]
    assert data["configured_models"]["GEMINI_FALLBACK_MODEL"] == ""
