import pytest
import httpx
from sqlalchemy import select, update

from app.core.config import Settings
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import Application, AuditLog, Citizen, ConsentRecord
from app.services.application_service import create_application, mask_audit_text
from app.services.assist_service import AssistService

settings = Settings()


def test_mask_audit_text() -> None:
    # 1. Truncation to 200 chars
    long_text = "A" * 300
    assert len(mask_audit_text(long_text)) == 200

    # 2. Aadhaar masking: 12 digits
    sample_aadhaar = "My Aadhaar is 1234 5678 9012 please check"
    masked = mask_audit_text(sample_aadhaar)
    assert "1234 5678 9012" not in masked
    assert "XXXX-XXXX-9012" in masked

    sample_aadhaar_dash = "Aadhaar: 1234-5678-9012"
    assert "XXXX-XXXX-9012" in mask_audit_text(sample_aadhaar_dash)

    # 3. Phone masking: 10 digits starting with 6-9
    sample_phone = "Call me at 9876543210 immediately"
    masked_phone = mask_audit_text(sample_phone)
    assert "9876543210" not in masked_phone
    assert "98XXXXXX10" in masked_phone


@pytest.mark.asyncio
async def test_wrong_domain_returns_400() -> None:
    """Requirement 1: Resolve domain from scheme definition; return 400 if explicit domain doesn't match."""
    await seed_database()
    token = generate_citizen_token(1)  # Aarav Gowda
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # POST_MATRIC_MERIT is a scholarship scheme; providing domain="welfare" must return 400
        res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 1,
                "domain": "welfare",
                "scheme_code": "POST_MATRIC_MERIT",
            },
            headers={"X-Citizen-Token": token},
        )
        assert res.status_code == 400
        assert "belongs to domain 'scholarship'" in res.json()["detail"]


@pytest.mark.asyncio
async def test_duplicate_application_protection_and_resubmission_after_reject() -> None:
    """Requirement 2: Return 409 with ref_no if active application exists; allow re-submit if REJECTED."""
    await seed_database()
    # In seed data, Aarav (citizen 1) has APP-DEMO-AUTO-01 for RATION_BPL in AUTO_APPROVED
    token = generate_citizen_token(1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Attempting duplicate active application -> 409 with ref_no
        dup_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 1,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
            },
            headers={"X-Citizen-Token": token},
        )
        assert dup_res.status_code == 409
        body = dup_res.json()
        assert body["ref_no"] == "APP-DEMO-AUTO-01"
        assert body["status"] == "AUTO_APPROVED"

        # 2. Now transition the application to REJECTED via DB
        async with async_session_maker() as session:
            await session.execute(
                update(Application)
                .where(Application.ref_no == "APP-DEMO-AUTO-01")
                .values(status="REJECTED")
            )
            await session.commit()

        # 3. Citizen can now re-submit for RATION_BPL
        resubmit_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 1,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
            },
            headers={"X-Citizen-Token": token},
        )
        assert resubmit_res.status_code == 201
        resub_data = resubmit_res.json()
        assert resub_data["ref_no"] != "APP-DEMO-AUTO-01"
        assert resub_data["scheme_code"] == "RATION_BPL"


@pytest.mark.asyncio
async def test_idempotency_key_replay() -> None:
    """Requirement 3: Replay with same Idempotency-Key returns original application (200) without extra rows."""
    await seed_database()
    token = generate_citizen_token(2)  # Sunita Sharma
    transport = httpx.ASGITransport(app=app)
    idem_key = "test-idem-key-abc-123"

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Initial submission with Idempotency-Key
        r1 = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 2,
                "domain": "welfare",
                "scheme_code": "PENSION_SENIOR",
            },
            headers={"X-Citizen-Token": token, "Idempotency-Key": idem_key},
        )
        assert r1.status_code == 201
        data1 = r1.json()
        ref_no_1 = data1["ref_no"]

        # 2. Replay with same Idempotency-Key
        r2 = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 2,
                "domain": "welfare",
                "scheme_code": "PENSION_SENIOR",
            },
            headers={"X-Citizen-Token": token, "Idempotency-Key": idem_key},
        )
        assert r2.status_code == 200
        data2 = r2.json()
        assert data2["ref_no"] == ref_no_1

        # 3. Verify exactly one application row was created
        async with async_session_maker() as session:
            res = await session.execute(
                select(Application).where(
                    Application.citizen_id == 2,
                    Application.idempotency_key == idem_key,
                )
            )
            apps = res.scalars().all()
            assert len(apps) == 1


@pytest.mark.asyncio
async def test_consent_handling_and_evidence() -> None:
    """Requirement 4: Consent required for domain. Assist channel auto-records consent with evidence."""
    await seed_database()
    # Create new citizen without prior consent
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "New Citizen",
                "phone": "9123456789",
                "pincode": "560001",
                "preferred_lang": "en",
            },
        )
        assert c_res.status_code == 201
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)

        # 1. Direct API channel without consent returns 403
        api_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": cid,
                "domain": "welfare",
                "scheme_code": "PENSION_SENIOR",
            },
            headers={"X-Citizen-Token": token},
        )
        assert api_res.status_code == 403
        assert "Consent required" in api_res.json()["detail"]

        # 2. Direct call to create_application with channel="assist" auto-records consent
        async with async_session_maker() as session:
            cit = (await session.execute(select(Citizen).where(Citizen.id == cid))).scalar_one()
            app_obj, created = await create_application(
                db=session,
                citizen=cit,
                scheme_code="PENSION_SENIOR",
                channel="assist",
                transcript_snippet="Citizen confirmed: Yes please submit for 9123456789",
            )
            assert created is True
            assert app_obj.ref_no.startswith("APP-")

            # Verify consent record was created with masked evidence
            c_rec = (await session.execute(
                select(ConsentRecord).where(
                    ConsentRecord.citizen_id == cid,
                    ConsentRecord.purpose == "welfare",
                )
            )).scalar_one_or_none()
            assert c_rec is not None
            assert c_rec.evidence is not None
            assert "9123456789" not in c_rec.evidence
            assert "91XXXXXX89" in c_rec.evidence


@pytest.mark.asyncio
async def test_audit_log_actor_channel_and_transcript_masking() -> None:
    """Requirement 6: Audit log includes channel, actor, and masked transcript snippet."""
    await seed_database()
    async with async_session_maker() as session:
        await session.execute(
            update(Application)
            .where(Application.citizen_id == 2)
            .values(status="REJECTED")
        )
        await session.commit()

        cit = (await session.execute(select(Citizen).where(Citizen.id == 2))).scalar_one()
        app_obj, _ = await create_application(
            db=session,
            citizen=cit,
            scheme_code="POST_MATRIC_MERIT",
            channel="voice",
            transcript_snippet="User Aadhaar 1234 5678 9012 said submit now",
        )

        audit_entry = (await session.execute(
            select(AuditLog).where(AuditLog.application_id == app_obj.id)
        )).scalars().first()

        assert audit_entry is not None
        assert audit_entry.actor == f"citizen:{cit.id}"
        assert audit_entry.action == "APPLICATION_SUBMITTED_VOICE"
        assert audit_entry.details["channel"] == "voice"
        assert "1234 5678 9012" not in audit_entry.details["transcript_snippet"]
        assert "XXXX-XXXX-9012" in audit_entry.details["transcript_snippet"]


@pytest.mark.asyncio
async def test_list_citizen_applications_pagination_and_security() -> None:
    """Requirement 7: GET /api/v1/citizens/{citizen_id}/applications is paginated and 403 on others."""
    await seed_database()
    token1 = generate_citizen_token(1)  # Aarav
    token2 = generate_citizen_token(2)  # Sunita
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Other citizen cannot view citizen 1's applications (403)
        res_forbidden = await client.get(
            "/api/v1/citizens/1/applications",
            headers={"X-Citizen-Token": token2},
        )
        assert res_forbidden.status_code == 403

        # 2. Own citizen can view applications, paginated
        res_own = await client.get(
            "/api/v1/citizens/1/applications?limit=10&offset=0",
            headers={"X-Citizen-Token": token1},
        )
        assert res_own.status_code == 200
        data = res_own.json()
        assert "items" in data
        assert "total" in data
        assert data["limit"] == 10
        assert data["offset"] == 0
        assert data["total"] >= 1
        assert data["items"][0]["citizen_id"] == 1


@pytest.mark.asyncio
async def test_documents_added_recheck() -> None:
    """Requirement 7: POST /api/v1/applications/{ref_no}/documents-added re-evaluates MISSING_DOCS."""
    await seed_database()
    # In seed data, APP-DEMO-MISSING-03 belongs to Sunita (citizen 2), status MISSING_DOCS
    token2 = generate_citizen_token(2)
    token1 = generate_citizen_token(1)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Other citizen cannot recheck (403)
        res_403 = await client.post(
            "/api/v1/applications/APP-DEMO-MISSING-03/documents-added",
            headers={"X-Citizen-Token": token1},
        )
        assert res_403.status_code == 403

        # 2. Non-MISSING_DOCS application returns 409
        # Aarav's APP-DEMO-AUTO-01 is AUTO_APPROVED
        res_409 = await client.post(
            "/api/v1/applications/APP-DEMO-AUTO-01/documents-added",
            headers={"X-Citizen-Token": token1},
        )
        assert res_409.status_code == 409

        # 3. Valid recheck for Sunita's MISSING_DOCS application
        res_recheck = await client.post(
            "/api/v1/applications/APP-DEMO-MISSING-03/documents-added",
            headers={"X-Citizen-Token": token2},
        )
        assert res_recheck.status_code == 200
        updated_data = res_recheck.json()
        assert updated_data["ref_no"] == "APP-DEMO-MISSING-03"

        # Verify AuditLog has DOCS_ADDED_RECHECK
        async with async_session_maker() as session:
            audit = (await session.execute(
                select(AuditLog).where(
                    AuditLog.application_id == updated_data["id"],
                    AuditLog.action == "DOCS_ADDED_RECHECK",
                )
            )).scalar_one_or_none()
            assert audit is not None
            assert audit.actor == "citizen:2"
            assert audit.details["previous_status"] == "MISSING_DOCS"


@pytest.mark.asyncio
async def test_assist_and_api_produce_identical_rule_reports() -> None:
    """Requirement: Assist and API submissions produce identical rule_report structures for the same citizen."""
    await seed_database()
    token = generate_citizen_token(1)  # Aarav Gowda
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. First, delete seeded applications for Aarav so duplicate check doesn't block
        async with async_session_maker() as session:
            await session.execute(
                update(Application)
                .where(Application.citizen_id == 1)
                .values(status="REJECTED")
            )
            await session.commit()

        # Submit via API channel
        api_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": 1,
                "domain": "welfare",
                "scheme_code": "RATION_BPL",
                "form_data": {"commercial_zone": "industrial"},
            },
            headers={"X-Citizen-Token": token},
        )
        assert api_res.status_code == 201
        api_app = api_res.json()

        # Mark that application REJECTED so we can submit via AssistService
        async with async_session_maker() as session:
            await session.execute(
                update(Application)
                .where(Application.ref_no == api_app["ref_no"])
                .values(status="REJECTED")
            )
            await session.commit()

            cit = (await session.execute(select(Citizen).where(Citizen.id == 1))).scalar_one()
            assist = AssistService()
            assist_res = await assist.submit_application(
                db=session,
                citizen=cit,
                scheme_code="RATION_BPL",
                domain="welfare",
                is_confirmed=True,
                extra_inputs={"commercial_zone": "industrial"},
                transcript_snippet="Yes proceed",
            )
            assert assist_res["status"] == "SUBMITTED"

            # Compare rule reports
            app2 = (await session.execute(
                select(Application).where(Application.ref_no == assist_res["ref_no"])
            )).scalar_one()

            # Rule reports should have identical keys, recommendation, status, passed_rules, failed_rules
            assert api_app["rule_report"]["status"] == app2.rule_report["status"]
            assert api_app["rule_report"]["recommendation"] == app2.rule_report["recommendation"]
            assert api_app["rule_report"]["passed_rules"] == app2.rule_report["passed_rules"]
            assert api_app["rule_report"]["failed_rules"] == app2.rule_report["failed_rules"]
            assert api_app["rule_report"]["ignored_inputs"] == app2.rule_report["ignored_inputs"]
