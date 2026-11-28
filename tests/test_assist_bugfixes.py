import asyncio
from datetime import datetime, timedelta, timezone
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.security import generate_citizen_token
from app.db import session as db_session
from app.db.seed import reset_database, seed_database
from app.main import app
from app.models.entities import Application, AssistSession, Citizen
from app.services.application_service import create_application
from app.services.assist_service import AssistService, classify_confirmation, confirm_and_submit


def test_classify_confirmation_unit():
    """Unit tests for classify_confirmation covering en, hi, kn and negative phrases."""
    # Negated / uncertain phrases -> AMBIGUOUS
    assert classify_confirmation("I'm not sure") == "AMBIGUOUS"
    assert classify_confirmation("not sure") == "AMBIGUOUS"
    assert classify_confirmation("maybe") == "AMBIGUOUS"
    assert classify_confirmation("dont know") == "AMBIGUOUS"
    assert classify_confirmation("don't know") == "AMBIGUOUS"
    assert classify_confirmation("gottilla") == "AMBIGUOUS"
    assert classify_confirmation("unsure") == "AMBIGUOUS"

    # Whole-word confirmation in English (<= 4 tokens)
    assert classify_confirmation("sure") == "CONFIRM"
    assert classify_confirmation("yes") == "CONFIRM"
    assert classify_confirmation("yeah") == "CONFIRM"
    assert classify_confirmation("yep") == "CONFIRM"
    assert classify_confirmation("ok") == "CONFIRM"
    assert classify_confirmation("okay") == "CONFIRM"
    assert classify_confirmation("confirm") == "CONFIRM"
    assert classify_confirmation("proceed") == "CONFIRM"
    assert classify_confirmation("yes please") == "CONFIRM"
    assert classify_confirmation("yes kindly proceed") == "CONFIRM"

    # Whole-word confirmation in Hindi
    assert classify_confirmation("haan") == "CONFIRM"
    assert classify_confirmation("haa") == "CONFIRM"
    assert classify_confirmation("हाँ") == "CONFIRM"
    assert classify_confirmation("हां") == "CONFIRM"
    assert classify_confirmation("sahi") == "CONFIRM"
    assert classify_confirmation("theek hai") == "CONFIRM"
    assert classify_confirmation("ठीक है") == "CONFIRM"
    assert classify_confirmation("theek hai ji") == "CONFIRM"

    # Whole-word confirmation in Kannada
    assert classify_confirmation("houdu") == "CONFIRM"
    assert classify_confirmation("sari") == "CONFIRM"
    assert classify_confirmation("ಹೌದು") == "CONFIRM"
    assert classify_confirmation("ಸರಿ") == "CONFIRM"

    # Rejection: negative phrases
    assert classify_confirmation("no") == "REJECT"
    assert classify_confirmation("nope") == "REJECT"
    assert classify_confirmation("cancel") == "REJECT"
    assert classify_confirmation("stop") == "REJECT"
    assert classify_confirmation("no thanks") == "REJECT"
    assert classify_confirmation("don't submit") == "REJECT"
    assert classify_confirmation("do not apply") == "REJECT"
    assert classify_confirmation("dont proceed") == "REJECT"
    assert classify_confirmation("nahi") == "REJECT"
    assert classify_confirmation("na") == "REJECT"
    assert classify_confirmation("mat karo") == "REJECT"
    assert classify_confirmation("नहीं") == "REJECT"
    assert classify_confirmation("illa") == "REJECT"
    assert classify_confirmation("beda") == "REJECT"
    assert classify_confirmation("ಇಲ್ಲ") == "REJECT"
    assert classify_confirmation("ಬೇಡ") == "REJECT"

    # OTHER: Other content words, question marks, >4 tokens, or removed verbs (apply/submit)
    assert classify_confirmation("apply for housing subsidy") == "OTHER"
    assert classify_confirmation("ok what documents do I need") == "OTHER"
    assert classify_confirmation("what is this?") == "OTHER"
    assert classify_confirmation("submit") == "OTHER"
    assert classify_confirmation("apply") == "OTHER"
    assert classify_confirmation("yes yes yes yes yes") == "OTHER"
    assert classify_confirmation("check my vault") == "OTHER"
    assert classify_confirmation("I know about this") == "OTHER"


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
        assert data2["application_ref"] is None
        assert "yes" in data2["reply"].lower()
        assert "no" in data2["reply"].lower()


@pytest.mark.asyncio
async def test_scholarship_confirm_uses_domain_scholarship():
    """Test requirement 4: scholarship confirm uses domain 'scholarship' instead of 'welfare'."""
    await reset_database()

    phone_unique = f"9876{uuid.uuid4().int % 1000000:06d}"
    async with db_session.async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone=phone_unique,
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
            json={"citizen_id": cid, "message": "Apply for POST_MATRIC_MERIT", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        # Confirm submission with "YES, confirm"
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": cid, "message": "YES, confirm", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        ref_no = res2.json()["application_ref"]
        print("PYTEST REF_NO:", ref_no, "reply:", res2.json().get("reply"))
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
        res1 = await ac.post(
            "/api/v1/assist",
            headers={"X-Citizen-Token": token1},
            json={"citizen_id": 1, "message": "Hello"},
        )
        assert res1.status_code == 200
        sid_1 = res1.json()["session_id"]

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

    phone_unique = f"9875{uuid.uuid4().int % 1000000:06d}"
    async with db_session.async_session_maker() as session:
        citizen = Citizen(
            full_name="Aarav Gowda",
            phone=phone_unique,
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

        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": cid, "message": "Am I eligible for RATION_BPL?", "lang": "en"},
        )
        assert res.status_code == 200
        reply = res.json()["reply"]

        assert "good news" not in reply.lower()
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

        assert "vault" in reply.lower() or "verified documents" in reply.lower()
        assert "pension_senior" not in reply.lower()


@pytest.mark.asyncio
async def test_apply_for_housing_subsidy_while_ration_pending_clears_pending():
    """'apply for housing subsidy' while RATION_BPL is pending does NOT submit RATION_BPL and pending state is cleared."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        # Turn 1: Apply for RATION_BPL
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "Apply for RATION_BPL", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        # Turn 2: Switch to housing subsidy
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "apply for housing subsidy", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        data2 = res2.json()

        # Must NOT submit RATION_BPL
        assert data2["application_ref"] is None
        # Must note that previous application was not submitted
        assert "not submitted" in data2["reply"].lower() or "पिछला आवेदन" in data2["reply"] or "ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ" in data2["reply"]


@pytest.mark.asyncio
async def test_check_my_vault_while_pending_clears_pending():
    """'check my vault' while pending returns the vault summary and clears pending."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "Apply for RATION_BPL", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "check my vault", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["application_ref"] is None
        assert "not submitted" in data2["reply"].lower() or "ಸಲ್ಲಿಸಲಾಗಿಲ್ಲ" in data2["reply"]
        assert "vault" in data2["reply"].lower() or "verified documents" in data2["reply"].lower()

    # Verify session has pending_confirmation cleared
    async with db_session.async_session_maker() as session:
        stmt = select(AssistSession).where(AssistSession.id == sid)
        res = await session.execute(stmt)
        sess = res.scalar_one_or_none()
        assert sess is not None
        assert sess.pending_confirmation is None


@pytest.mark.asyncio
async def test_three_ambiguous_replies_clear_it():
    """Three ambiguous replies clear the pending confirmation."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "Apply for RATION_BPL", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        # Ambiguous 1
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "not sure", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        assert "confirm" in res2.json()["reply"].lower() or "yes" in res2.json()["reply"].lower()

        # Ambiguous 2
        res3 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "maybe", "session_id": sid, "lang": "en"},
        )
        assert res3.status_code == 200
        assert "confirm" in res3.json()["reply"].lower() or "yes" in res3.json()["reply"].lower()

        # Ambiguous 3 -> cleared
        res4 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "don't know", "session_id": sid, "lang": "en"},
        )
        assert res4.status_code == 200
        reply4 = res4.json()["reply"]
        assert "cancelled" in reply4.lower() or "nothing was submitted" in reply4.lower() or "ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ" in reply4

    # Verify pending state cleared in DB
    async with db_session.async_session_maker() as session:
        stmt = select(AssistSession).where(AssistSession.id == sid)
        res = await session.execute(stmt)
        sess = res.scalar_one_or_none()
        assert sess is not None
        assert sess.pending_confirmation is None


@pytest.mark.asyncio
async def test_expired_pending_plus_yes_submits_nothing():
    """Expired pending + 'yes' submits nothing."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "Apply for RATION_BPL", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

    # Manually backdate pending_set_at to 10 minutes ago
    async with db_session.async_session_maker() as session:
        stmt = select(AssistSession).where(AssistSession.id == sid)
        res = await session.execute(stmt)
        sess = res.scalar_one_or_none()
        assert sess is not None
        p = dict(sess.pending_confirmation)
        p["pending_set_at"] = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
        sess.pending_confirmation = p
        await session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "yes", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["application_ref"] is None
        assert "expired" in data2["reply"].lower() or "no pending" in data2["reply"].lower()


@pytest.mark.asyncio
async def test_duration_does_not_start_ration_submission():
    """'how long is the processing duration of my application' does not start a ration submission."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "how long is the processing duration of my application", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["application_ref"] is None
        assert "ration_bpl" not in data["reply"].lower()
        assert "confirm" not in data["reply"].lower()


@pytest.mark.asyncio
async def test_track_my_application_returns_status_list():
    """'track my application' returns the status list of citizen's applications."""
    await seed_database()
    token = generate_citizen_token(1)

    # Pre-create an application for citizen 1
    async with db_session.async_session_maker() as session:
        cit = await session.get(Citizen, 1)
        app_obj, _ = await create_application(
            db=session,
            citizen=cit,
            scheme_code="PENSION_SENIOR",
            form_data={},
            channel="api",
        )
        ref_no = app_obj.ref_no
        await session.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "track my application", "lang": "en"},
        )
        assert res.status_code == 200
        reply = res.json()["reply"]
        assert ref_no in reply
        assert "PENSION_SENIOR" in reply


@pytest.mark.asyncio
async def test_apply_for_pension_scheme_starts_pension_confirmation():
    """'apply for the pension scheme' starts the pension confirmation."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "apply for the pension scheme", "lang": "en"},
        )
        assert res.status_code == 200
        data = res.json()
        reply = data["reply"].lower()
        # Should ask to confirm PENSION_SENIOR, not just dump list of schemes
        assert "pension_senior" in reply
        assert "confirm" in reply or "yes" in reply


@pytest.mark.asyncio
async def test_yes_for_existing_scheme_returns_conversational_duplicate():
    """'yes' for a scheme the citizen already has returns conversational duplicate reply without exception."""
    await seed_database()
    token = generate_citizen_token(1)

    # Citizen 1 already has RATION_BPL (APP-DEMO-AUTO-01) from seed_database
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        # Start a new session and apply for RATION_BPL
        res1 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "apply for RATION_BPL", "lang": "en"},
        )
        assert res1.status_code == 200
        sid = res1.json()["session_id"]

        # Confirm with "yes"
        res2 = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "yes", "session_id": sid, "lang": "en"},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert "APP-DEMO-AUTO-01" in data2["reply"]
        assert "already have an active application" in data2["reply"].lower()


@pytest.mark.asyncio
async def test_history_stored_masked():
    """User message stored in history must have PII masked."""
    await seed_database()
    token = generate_citizen_token(1)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        h = {"X-Citizen-Token": token}
        res = await ac.post(
            "/api/v1/assist",
            headers=h,
            json={"citizen_id": 1, "message": "My phone is 9876543210 and aadhaar 1234 5678 9012"},
        )
        assert res.status_code == 200
        sid = res.json()["session_id"]

    async with db_session.async_session_maker() as session:
        stmt = select(AssistSession).where(AssistSession.id == sid)
        res = await session.execute(stmt)
        sess = res.scalar_one_or_none()
        assert sess is not None
        hist = sess.history or []
        assert len(hist) > 0
        user_turn = hist[0]["content"]
        assert "9876543210" not in user_turn
        assert "1234 5678 9012" not in user_turn
        assert "XXXXXX3210" in user_turn
        assert "XXXX XXXX 9012" in user_turn


@pytest.mark.asyncio
async def test_llm_vault_summary_has_no_profile_values():
    """get_llm_vault_summary returned to LLM must have no profile values."""
    await seed_database()
    svc = AssistService()
    async with db_session.async_session_maker() as session:
        summary = await svc.get_llm_vault_summary(session, 1)
        assert "verified_profile" not in summary
        assert "verified_docs" in summary
        assert "total_documents" in summary


@pytest.mark.asyncio
async def test_shielded_submit_leaves_no_application_with_pending_still_set():
    """Shielded submit runs atomically even if cancelled."""
    await seed_database()

    async with db_session.async_session_maker() as session:
        sess = AssistSession(
            id="test-shielded-sess",
            citizen_id=1,
            history=[],
            pending_confirmation={"scheme_code": "HOUSING_SUBSIDY", "domain": "welfare", "pending_id": "test-pid-1"},
            updated_at=datetime.now(timezone.utc),
        )
        session.add(sess)
        await session.commit()

    inner_task = asyncio.create_task(
        confirm_and_submit(
            citizen_id=1,
            session_id="test-shielded-sess",
            pending={"scheme_code": "HOUSING_SUBSIDY", "domain": "welfare", "pending_id": "test-pid-1"},
            lang="en",
        )
    )

    async def caller_task():
        return await asyncio.shield(inner_task)

    task = asyncio.create_task(caller_task())
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    res = await inner_task
    assert res["application_ref"] is not None

    async with db_session.async_session_maker() as session:
        # Check that session pending_confirmation is None
        sess_db = await session.get(AssistSession, "test-shielded-sess")
        assert sess_db.pending_confirmation is None

        # Check application was created
        stmt = select(Application).where(Application.citizen_id == 1, Application.scheme_code == "HOUSING_SUBSIDY")
        res = await session.execute(stmt)
        app_obj = res.scalar_one_or_none()
        assert app_obj is not None
