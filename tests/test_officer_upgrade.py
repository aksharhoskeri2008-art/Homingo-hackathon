import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.security import generate_citizen_token
from app.db.seed import reset_database
from app.db.session import async_session_maker
from app.main import app
from app.models.entities import Application, DocumentAudit, VerifiedDocument

settings = Settings()
OFFICER_HEADERS = {"X-Officer-Key": settings.OFFICER_API_KEY}


@pytest.mark.asyncio
async def test_officer_queue_pagination_and_sorting() -> None:
    """1. Pagination and sorting on /officer/queue."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Default query: returns items and total
        res = await client.get("/api/v1/officer/queue", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()
        assert "items" in data
        assert "total" in data
        assert data["total"] >= 3
        assert data["limit"] == 20
        assert data["offset"] == 0

        # Pagination with limit=1, offset=0
        res_page1 = await client.get("/api/v1/officer/queue?limit=1&offset=0", headers=OFFICER_HEADERS)
        assert res_page1.status_code == 200
        d1 = res_page1.json()
        assert len(d1["items"]) == 1
        assert d1["total"] == data["total"]
        first_ref = d1["items"][0]["ref_no"]

        # Pagination with limit=1, offset=1
        res_page2 = await client.get("/api/v1/officer/queue?limit=1&offset=1", headers=OFFICER_HEADERS)
        assert res_page2.status_code == 200
        d2 = res_page2.json()
        assert len(d2["items"]) == 1
        second_ref = d2["items"][0]["ref_no"]
        assert first_ref != second_ref

        # Sorting: newest
        res_newest = await client.get("/api/v1/officer/queue?sort=newest", headers=OFFICER_HEADERS)
        assert res_newest.status_code == 200
        assert len(res_newest.json()["items"]) >= 2

        # Sorting: status
        res_status = await client.get("/api/v1/officer/queue?sort=status", headers=OFFICER_HEADERS)
        assert res_status.status_code == 200
        items = res_status.json()["items"]
        statuses = [item["status"] for item in items]
        assert statuses == sorted(statuses)


@pytest.mark.asyncio
async def test_officer_stats_known_dataset() -> None:
    """1. Stats values using a known seeded dataset and SQL aggregates."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/officer/stats", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()

        assert data["total_applications"] == 3
        counts = data["status_counts"]
        assert counts["AUTO_APPROVED"] == 1
        assert counts["OFFICER_REVIEW"] == 1
        assert counts["MISSING_DOCS"] == 1
        assert counts["APPROVED"] == 0
        assert counts["REJECTED"] == 0

        # 1 auto-approved out of 3 = 33.33%
        assert data["percent_auto_approved"] == 33.33

        # Processing time for auto-approved application must be > 0 (not 0.0)
        assert data["avg_processing_time_seconds"] > 0.0


@pytest.mark.asyncio
async def test_explainable_detail_contains_source_documents() -> None:
    """2. GET /officer/applications/{ref_no} returns source vault document per criterion, plus channel & transcript."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/officer/applications/APP-DEMO-AUTO-01", headers=OFFICER_HEADERS)
        assert res.status_code == 200
        data = res.json()

        assert data["ref_no"] == "APP-DEMO-AUTO-01"
        report = data["rule_report"]
        assert "criteria_results" in report
        criteria = report["criteria_results"]
        assert len(criteria) > 0

        # Each criterion must have source vault document info
        for c in criteria:
            src_doc = c.get("source_document")
            assert src_doc is not None
            assert "id" in src_doc
            assert "doc_type" in src_doc
            assert "confidence" in src_doc
            assert "warnings" in src_doc
            assert "internal_flags" in src_doc

        # Top-level and criterion level channel and transcript snippet
        assert "channel" in data
        assert "transcript_snippet" in data


@pytest.mark.asyncio
async def test_doc_approve_triggers_application_recheck() -> None:
    """3. Approving a NEEDS_REVIEW document updates status to VERIFIED, supersedes previous, and re-evaluates applications."""
    await reset_database()
    # Sunita Sharma (citizen 2) has APP-DEMO-MISSING-03 in MISSING_DOCS for POST_MATRIC_MERIT
    # Insert a document in NEEDS_REVIEW for citizen 2
    async with async_session_maker() as session:
        doc = VerifiedDocument(
            citizen_id=2,
            doc_type="income",
            doc_hash="hash_income_sunita_pending",
            extracted_data={"annual_income": 80000, "state": "Karnataka"},
            confidence=0.95,
            status="NEEDS_REVIEW",
            source="upload",
            warnings=["Please verify seal"],
            internal_flags={"fraud_risk": "low"},
            is_current=False,
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        doc_id = doc.id

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Document appears in list
        list_res = await client.get("/api/v1/officer/documents?status=NEEDS_REVIEW", headers=OFFICER_HEADERS)
        assert list_res.status_code == 200
        assert any(d["id"] == doc_id for d in list_res.json()["items"])

        # Approve the document
        dec_res = await client.post(
            f"/api/v1/officer/documents/{doc_id}/decision",
            json={"decision": "approve", "remarks": "Income certificate verified manually by officer"},
            headers=OFFICER_HEADERS,
        )
        assert dec_res.status_code == 200
        dec_data = dec_res.json()
        assert dec_data["status"] == "VERIFIED"
        assert dec_data["is_current"] is True
        assert dec_data["verified_at"] is not None

        # Verify DocumentAudit record was created
        async with async_session_maker() as session:
            da = (await session.execute(
                select(DocumentAudit).where(DocumentAudit.doc_id == doc_id)
            )).scalar_one_or_none()
            assert da is not None
            assert da.decision == "approve"
            assert "verified manually" in da.remarks

            # Verify that Sunita's application was re-evaluated and has DOCS_ADDED_RECHECK audit
            app_recheck = (await session.execute(
                select(Application)
                .where(Application.ref_no == "APP-DEMO-MISSING-03")
                .options(selectinload(Application.audit_logs))
            )).scalar_one()
            # Sunita's income doc is now verified, so it re-evaluates
            recheck_audits = [a for a in app_recheck.audit_logs if a.action == "DOCS_ADDED_RECHECK"]
            assert len(recheck_audits) >= 1


@pytest.mark.asyncio
async def test_doc_reject_without_remarks_returns_400() -> None:
    """3. Rejecting a document without remarks returns 400; with remarks sets REJECTED and is_current=False."""
    await reset_database()
    async with async_session_maker() as session:
        doc = VerifiedDocument(
            citizen_id=1,
            doc_type="income",
            doc_hash="hash_income_reject_test",
            extracted_data={},
            confidence=0.5,
            status="NEEDS_REVIEW",
            source="upload",
            warnings=["Blurry"],
            internal_flags={},
            is_current=False,
        )
        session.add(doc)
        await session.commit()
        await session.refresh(doc)
        doc_id = doc.id

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Missing or empty remarks -> 400
        r_bad = await client.post(
            f"/api/v1/officer/documents/{doc_id}/decision",
            json={"decision": "reject", "remarks": "   "},
            headers=OFFICER_HEADERS,
        )
        assert r_bad.status_code == 400
        assert "Remarks are required" in r_bad.json()["detail"]

        # Valid reject with remarks -> 200
        r_ok = await client.post(
            f"/api/v1/officer/documents/{doc_id}/decision",
            json={"decision": "reject", "remarks": "Document scan is completely unreadable"},
            headers=OFFICER_HEADERS,
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "REJECTED"
        assert r_ok.json()["is_current"] is False


@pytest.mark.asyncio
async def test_deciding_verified_doc_returns_409() -> None:
    """3. Only documents in NEEDS_REVIEW or PENDING can be decided (409 otherwise)."""
    await reset_database()
    # Find an already VERIFIED doc (Aarav's Aadhaar)
    async with async_session_maker() as session:
        doc = (await session.execute(
            select(VerifiedDocument).where(VerifiedDocument.status == "VERIFIED")
        )).scalars().first()
        assert doc is not None
        doc_id = doc.id

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/officer/documents/{doc_id}/decision",
            json={"decision": "approve", "remarks": "Already verified"},
            headers=OFFICER_HEADERS,
        )
        assert res.status_code == 409
        assert "Only documents in NEEDS_REVIEW or PENDING can be decided" in res.json()["detail"]


@pytest.mark.asyncio
async def test_request_documents_and_citizen_notifications() -> None:
    """4 & 5. request-documents creates a notification the citizen can read and mark read."""
    await reset_database()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Invalid doc_types -> 400
        bad_req = await client.post(
            "/api/v1/officer/applications/APP-DEMO-REVIEW-02/request-documents",
            json={"doc_types": ["non_existent_doc_type"], "message": "Please re-upload"},
            headers=OFFICER_HEADERS,
        )
        assert bad_req.status_code == 400

        # Valid request-documents for Rajesh (citizen 3, APP-DEMO-REVIEW-02)
        req_res = await client.post(
            "/api/v1/officer/applications/APP-DEMO-REVIEW-02/request-documents",
            json={"doc_types": ["income", "domicile"], "message": "Please upload a current income certificate"},
            headers=OFFICER_HEADERS,
        )
        assert req_res.status_code == 200
        assert req_res.json()["status"] == "MISSING_DOCS"

        # Citizen 3 reads notifications
        rajesh_token = generate_citizen_token(3)
        notif_res = await client.get(
            "/api/v1/citizens/3/notifications",
            headers={"X-Citizen-Token": rajesh_token},
        )
        assert notif_res.status_code == 200
        n_data = notif_res.json()
        assert n_data["total"] >= 1
        assert n_data["unread_count"] >= 1
        notif_item = next(n for n in n_data["items"] if n["type"] == "DOCUMENTS_REQUESTED")
        notif_id = notif_item["id"]
        assert notif_item["read_at"] is None

        # Other citizen cannot access citizen 3's notifications (403)
        other_token = generate_citizen_token(1)
        forbidden_res = await client.get(
            "/api/v1/citizens/3/notifications",
            headers={"X-Citizen-Token": other_token},
        )
        assert forbidden_res.status_code == 403

        # Citizen marks notification as read
        read_res = await client.post(
            f"/api/v1/citizens/3/notifications/{notif_id}/read",
            headers={"X-Citizen-Token": rajesh_token},
        )
        assert read_res.status_code == 200
        assert read_res.json()["read_at"] is not None

        # Re-fetch notifications: unread_count is reduced
        notif_res2 = await client.get(
            "/api/v1/citizens/3/notifications",
            headers={"X-Citizen-Token": rajesh_token},
        )
        assert notif_res2.json()["unread_count"] == n_data["unread_count"] - 1


@pytest.mark.asyncio
async def test_officer_routes_require_officer_key_401() -> None:
    """6. Keep every officer route behind require_officer_key (returns 401 without valid key)."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        routes_to_test = [
            ("GET", "/api/v1/officer/queue"),
            ("GET", "/api/v1/officer/stats"),
            ("GET", "/api/v1/officer/applications/APP-DEMO-AUTO-01"),
            ("GET", "/api/v1/officer/documents"),
            ("POST", "/api/v1/officer/documents/1/decision"),
            ("POST", "/api/v1/officer/applications/APP-DEMO-AUTO-01/request-documents"),
            ("POST", "/api/v1/officer/applications/APP-DEMO-AUTO-01/decision"),
        ]
        for method, route in routes_to_test:
            if method == "GET":
                res = await client.get(route)
            else:
                res = await client.post(route, json={})
            assert res.status_code == 401, f"{method} {route} should return 401 without officer key, got {res.status_code}"
