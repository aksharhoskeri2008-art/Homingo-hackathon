import httpx
import pytest

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app

settings = get_settings()


@pytest.mark.asyncio
async def test_full_application_and_officer_lifecycle() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    officer_headers = {"X-Officer-Key": settings.OFFICER_API_KEY}

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a citizen matching mock extraction name "Aarav Gowda"
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Aarav Gowda",
                "phone": "9666778899",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        assert c_res.status_code == 201
        citizen_id = c_res.json()["id"]
        token = generate_citizen_token(citizen_id)
        citizen_headers = {"X-Citizen-Token": token}

        # 2. Grant consent for welfare applications
        consent_res = await client.post(
            f"/api/v1/citizens/{citizen_id}/consent",
            json={"purpose": "welfare"},
            headers=citizen_headers,
        )
        assert consent_res.status_code == 201

        # 3. Verify Aadhaar and Income documents into CitizenVault
        aadhaar_bytes = b"\x89PNG_aadhaar_lifecycle_" + str(citizen_id).encode()
        doc1_res = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", aadhaar_bytes, "image/png")},
            headers=citizen_headers,
        )
        assert doc1_res.status_code == 200
        aadhaar_doc_id = doc1_res.json()["id"]

        income_bytes = b"%PDF-1.4_income_lifecycle_" + str(citizen_id).encode()
        doc2_res = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "income"},
            files={"file": ("income.pdf", income_bytes, "application/pdf")},
            headers=citizen_headers,
        )
        assert doc2_res.status_code == 200
        income_doc_id = doc2_res.json()["id"]

        domicile_bytes = b"%PDF-1.4_domicile_lifecycle_" + str(citizen_id).encode()
        doc3_res = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "domicile"},
            files={"file": ("domicile.pdf", domicile_bytes, "application/pdf")},
            headers=citizen_headers,
        )
        assert doc3_res.status_code == 200

        # 4. Apply for Welfare Scheme (PENSION_SENIOR -> OFFICER_REVIEW due to age rule)
        app_res = await client.post(
            "/api/v1/applications",
            json={
                "citizen_id": citizen_id,
                "domain": "welfare",
                "scheme_code": "PENSION_SENIOR",
                "form_data": {},
            },
            headers=citizen_headers,
        )
        assert app_res.status_code == 201
        app_data = app_res.json()
        ref_no = app_data["ref_no"]
        assert ref_no.startswith("APP-")
        assert app_data["status"] == "OFFICER_REVIEW"
        assert aadhaar_doc_id in app_data["vault_doc_ids"]
        assert income_doc_id in app_data["vault_doc_ids"]

        # Verify snapshot rule_report has criteria_results
        report = app_data["rule_report"]
        assert "criteria_results" in report
        assert len(report["criteria_results"]) > 0

        # Verify initial system AuditLog entry
        assert len(app_data["audit_logs"]) >= 1
        assert app_data["audit_logs"][0]["actor"] == "system"
        assert app_data["audit_logs"][0]["action"] == "APPLICATION_SUBMITTED"

        # 5. Citizen tracks application status via GET /api/v1/applications/{ref_no}
        track_res = await client.get(
            f"/api/v1/applications/{ref_no}",
            headers=citizen_headers,
        )
        assert track_res.status_code == 200
        assert track_res.json()["ref_no"] == ref_no

        # 6. Officer checks queue via GET /api/v1/officer/queue
        queue_res = await client.get(
            "/api/v1/officer/queue?domain=welfare",
            headers=officer_headers,
        )
        assert queue_res.status_code == 200
        queue_data = queue_res.json()
        queue = queue_data["items"] if isinstance(queue_data, dict) and "items" in queue_data else queue_data
        target_item = next((item for item in queue if item["ref_no"] == ref_no), None)
        assert target_item is not None
        assert "summary" in target_item
        assert len(target_item["passed_checks"]) > 0

        # 7. Officer views full application details
        detail_res = await client.get(
            f"/api/v1/officer/applications/{ref_no}",
            headers=officer_headers,
        )
        assert detail_res.status_code == 200
        assert detail_res.json()["ref_no"] == ref_no

        # 8. Rejection without remarks must fail with 400
        bad_decision_res = await client.post(
            f"/api/v1/officer/applications/{ref_no}/decision",
            json={"action": "REJECT", "remarks": ""},
            headers=officer_headers,
        )
        assert bad_decision_res.status_code == 400
        assert "Remarks are required" in bad_decision_res.json()["detail"]

        # 9. Officer approves application
        decision_res = await client.post(
            f"/api/v1/officer/applications/{ref_no}/decision",
            json={"action": "APPROVE", "remarks": "Verified and sanctioned by Tahsildar", "officer_id": "officer_blr_01"},
            headers=officer_headers,
        )
        assert decision_res.status_code == 200
        decided_app = decision_res.json()
        assert decided_app["status"] == "APPROVED"

        # Verify officer audit log entry and correct previous_status
        assert len(decided_app["audit_logs"]) >= 2
        last_audit = decided_app["audit_logs"][-1]
        assert last_audit["actor"] == "officer_blr_01"
        assert last_audit["action"] == "OFFICER_APPROVED"
        assert last_audit["details"]["previous_status"] == "OFFICER_REVIEW"
        assert "Verified and sanctioned" in last_audit["details"]["remarks"]

        # Final state check: further decisions on APPROVED must return 409 Conflict
        final_state_res = await client.post(
            f"/api/v1/officer/applications/{ref_no}/decision",
            json={"action": "REJECT", "remarks": "Cannot reject already approved application"},
            headers=officer_headers,
        )
        assert final_state_res.status_code == 409
        assert "final state" in final_state_res.json()["detail"]

        # 10. Officer stats verification
        stats_res = await client.get(
            "/api/v1/officer/stats",
            headers=officer_headers,
        )
        assert stats_res.status_code == 200
        stats = stats_res.json()
        assert stats["total_applications"] >= 1
        assert "APPROVED" in stats["status_counts"]
        assert stats["status_counts"]["APPROVED"] >= 1
        assert stats["percent_auto_approved"] >= 0.0
