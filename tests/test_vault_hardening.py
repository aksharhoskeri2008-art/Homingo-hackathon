import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from unittest.mock import patch

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db import session as db_session
from app.db.seed import reset_database
from app.main import app
from app.models.entities import Citizen, VerifiedDocument


@pytest.mark.asyncio
async def test_reupload_needs_review_preserves_verified_document() -> None:
    """Item 1: Re-uploading a document resulting in NEEDS_REVIEW preserves existing VERIFIED document."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create citizen matching mock document name "Aarav Gowda"
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Aarav Gowda",
                "phone": "9812345001",
                "pincode": "560001",
                "preferred_lang": "kn",
            },
        )
        assert c_res.status_code == 201
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)
        headers = {"X-Citizen-Token": token}

        # 1. Initial successful upload -> VERIFIED
        good_bytes = b"\x89PNG\r\n\x1a\n_good_aarav_" + str(cid).encode()
        res1 = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", good_bytes, "image/png")},
            headers=headers,
        )
        assert res1.status_code == 200
        doc1 = res1.json()
        assert doc1["status"] == "VERIFIED"
        assert doc1["is_current"] is True
        verified_doc_id = doc1["id"]

        # 2. Re-upload with simulated name mismatch resulting in NEEDS_REVIEW
        review_bytes = b"\x89PNG\r\n\x1a\n_review_kavitha_" + str(cid).encode()
        with patch(
            "app.services.vault_service.extract_document_fields",
            return_value={
                "fields": {"name": "Completely Different Name", "id_last4": "9999"},
                "confidence": 0.95,
                "is_legible": True,
                "warnings": [],
                "source": "live",
            },
        ):
            res2 = await client.post(
                "/api/v1/documents/verify",
                data={"citizen_id": cid, "doc_type": "aadhaar"},
                files={"file": ("aadhaar.png", review_bytes, "image/png")},
                headers=headers,
            )
            assert res2.status_code == 200
            doc2 = res2.json()
            assert doc2["status"] == "NEEDS_REVIEW"
            assert doc2["is_current"] is False

        # 3. Verify vault still retains original VERIFIED document as current
        v_res = await client.get(f"/api/v1/citizens/{cid}/vault", headers=headers)
        assert v_res.status_code == 200
        vault_docs = v_res.json()["documents"]
        assert len(vault_docs) == 1
        assert vault_docs[0]["id"] == verified_doc_id
        assert vault_docs[0]["status"] == "VERIFIED"
        assert vault_docs[0]["is_current"] is True


@pytest.mark.asyncio
async def test_duplicate_hash_warning_generic_for_citizen_and_detailed_for_officer() -> None:
    """Item 2: Duplicate-hash warning exposes no IDs to citizen; internal_flags exposed only to officer."""
    settings = get_settings()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create citizen A
        res_a = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Citizen Alpha",
                "phone": "9812345002",
                "pincode": "560002",
                "preferred_lang": "en",
            },
        )
        assert res_a.status_code == 201
        cid_a = res_a.json()["id"]
        token_a = generate_citizen_token(cid_a)

        # Create citizen B
        res_b = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Citizen Beta",
                "phone": "9812345003",
                "pincode": "560003",
                "preferred_lang": "en",
            },
        )
        assert res_b.status_code == 201
        cid_b = res_b.json()["id"]
        token_b = generate_citizen_token(cid_b)

        shared_bytes = b"%PDF-1.4 shared_income_certificate_content"

        # Citizen A uploads file
        up_a = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid_a, "doc_type": "income"},
            files={"file": ("income.pdf", shared_bytes, "application/pdf")},
            headers={"X-Citizen-Token": token_a},
        )
        assert up_a.status_code == 200

        # Citizen B uploads duplicate file
        up_b = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid_b, "doc_type": "income"},
            files={"file": ("income.pdf", shared_bytes, "application/pdf")},
            headers={"X-Citizen-Token": token_b},
        )
        assert up_b.status_code == 200
        doc_b = up_b.json()
        assert doc_b["status"] == "NEEDS_REVIEW"

        # Citizen-facing assertions
        assert "internal_flags" not in doc_b
        assert any("This file needs officer verification" in w for w in doc_b["warnings"])
        # No other citizen IDs exposed in warnings
        assert not any(str(cid_a) in w for w in doc_b["warnings"])
        assert not any("Fraud/Duplicate Alert" in w for w in doc_b["warnings"])

        # Officer-facing assertions
        officer_res = await client.get(
            f"/api/v1/officer/documents/{doc_b['id']}",
            headers={"X-Officer-Key": settings.OFFICER_API_KEY},
        )
        assert officer_res.status_code == 200
        officer_doc = officer_res.json()
        assert "internal_flags" in officer_doc
        flags = officer_doc["internal_flags"]
        assert "duplicate_file" in flags
        assert cid_a in flags["duplicate_file"]["other_citizen_ids"]


@pytest.mark.asyncio
async def test_magic_bytes_validation_rejects_garbage_bytes() -> None:
    """Item 3: Require magic bytes (%PDF, PNG, JPEG) to match declared MIME type."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create citizen
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Deepa Nair",
                "phone": "9812345004",
                "pincode": "560004",
                "preferred_lang": "ta",
            },
        )
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)
        headers = {"X-Citizen-Token": token}

        # 1. Declared PDF with garbage bytes (plain text)
        res_bad_pdf = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "income"},
            files={"file": ("income.pdf", b"GARBAGE_NOT_A_REAL_PDF", "application/pdf")},
            headers=headers,
        )
        assert res_bad_pdf.status_code == 400
        assert "invalid magic bytes" in res_bad_pdf.json()["detail"].lower()

        # 2. Declared PNG with PDF magic bytes
        res_bad_png = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", b"%PDF-1.4 Fake PNG", "image/png")},
            headers=headers,
        )
        assert res_bad_png.status_code == 400
        assert "invalid magic bytes" in res_bad_png.json()["detail"].lower()

        # 3. Disallowed MIME type
        res_bad_mime = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "aadhaar"},
            files={"file": ("test.txt", b"plain text", "text/plain")},
            headers=headers,
        )
        assert res_bad_mime.status_code == 400
        assert "only pdf, png, and jpeg" in res_bad_mime.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chunked_upload_aborts_with_413_on_oversized_file() -> None:
    """Item 4: Stream in chunks and abort with 413 once 5 MB is exceeded."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Suresh Raina",
                "phone": "9812345005",
                "pincode": "560005",
                "preferred_lang": "hi",
            },
        )
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)
        headers = {"X-Citizen-Token": token}

        # Oversized file: 5 MB + 100 bytes
        oversized_bytes = b"%PDF" + (b"A" * (5 * 1024 * 1024 + 100))
        res = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "income"},
            files={"file": ("huge.pdf", oversized_bytes, "application/pdf")},
            headers=headers,
        )
        assert res.status_code == 413
        assert "exceeds the maximum allowed limit of 5 MB" in res.json()["detail"]

        # Empty file (0 bytes) -> 400
        res_empty = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "income"},
            files={"file": ("empty.pdf", b"", "application/pdf")},
            headers=headers,
        )
        assert res_empty.status_code == 400


@pytest.mark.asyncio
async def test_partial_unique_index_enforces_one_current_doc_per_type() -> None:
    """Item 5: Partial unique index enforces only one is_current=True row per (citizen_id, doc_type)."""
    from app.db import session as db_session

    async with db_session.async_session_maker() as session:
        # Create test citizen
        citizen = Citizen(
            full_name="Index Test Citizen",
            phone="9812345006",
            pincode="560006",
            preferred_lang="en",
        )
        session.add(citizen)
        await session.flush()
        cid = citizen.id
        await session.commit()

        doc1 = VerifiedDocument(
            citizen_id=cid,
            doc_type="aadhaar",
            doc_hash="hash_idx_1",
            extracted_data={"name": "Index Test Citizen"},
            confidence=0.99,
            status="VERIFIED",
            source="mock",
            warnings=[],
            internal_flags={},
            is_current=True,
        )
        session.add(doc1)
        await session.commit()

        # Attempt to insert a second row with is_current=True for same citizen & doc_type
        doc2 = VerifiedDocument(
            citizen_id=cid,
            doc_type="aadhaar",
            doc_hash="hash_idx_2",
            extracted_data={"name": "Index Test Citizen"},
            confidence=0.99,
            status="VERIFIED",
            source="mock",
            warnings=[],
            internal_flags={},
            is_current=True,
        )
        session.add(doc2)
        with pytest.raises(IntegrityError):
            await session.commit()
        await session.rollback()

        # Inserting a superseded row with is_current=False succeeds
        doc3 = VerifiedDocument(
            citizen_id=cid,
            doc_type="aadhaar",
            doc_hash="hash_idx_3",
            extracted_data={"name": "Index Test Citizen"},
            confidence=0.99,
            status="SUPERSEDED",
            source="mock",
            warnings=[],
            internal_flags={},
            is_current=False,
        )
        session.add(doc3)
        await session.commit()
        assert doc3.id is not None


@pytest.mark.asyncio
async def test_citizen_create_validations_and_duplicate_phone() -> None:
    """Item 6: Validate phone with Indian mobile regex, unique phone 409, 6-digit pincode, supported lang."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Invalid phone (not starting with 6-9 or invalid length)
        res_bad_phone = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Test User",
                "phone": "1234567890",
                "pincode": "560001",
                "preferred_lang": "en",
            },
        )
        assert res_bad_phone.status_code == 422

        # 2. Invalid pincode (not 6 digits)
        res_bad_pin = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Test User",
                "phone": "9812345007",
                "pincode": "56001",
                "preferred_lang": "en",
            },
        )
        assert res_bad_pin.status_code == 422

        # 3. Unsupported preferred_lang
        res_bad_lang = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Test User",
                "phone": "9812345007",
                "pincode": "560001",
                "preferred_lang": "french",
            },
        )
        assert res_bad_lang.status_code == 422

        # 4. Valid citizen creation
        res_ok = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Valid Citizen",
                "phone": "9812345007",
                "pincode": "560001",
                "preferred_lang": "te",
            },
        )
        assert res_ok.status_code == 201

        # 5. Duplicate phone registration -> 409 Conflict
        res_dup = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Duplicate Citizen",
                "phone": "9812345007",
                "pincode": "560002",
                "preferred_lang": "hi",
            },
        )
        assert res_dup.status_code == 409
        assert "already exists" in res_dup.json()["detail"]


@pytest.mark.asyncio
async def test_reset_database_drops_recreates_and_reseeds() -> None:
    """Item 7: reset_database drops and recreates all tables, ensuring new columns/indexes exist."""
    await reset_database()

    async with db_session.async_session_maker() as session:
        # Check that seeded citizens are present
        res = await session.execute(select(Citizen))
        citizens = res.scalars().all()
        assert len(citizens) >= 5

        # Check that VerifiedDocument has the internal_flags column populated or accessible
        doc_res = await session.execute(select(VerifiedDocument))
        docs = doc_res.scalars().all()
        assert len(docs) > 0
        for doc in docs:
            assert hasattr(doc, "internal_flags")
            assert isinstance(doc.internal_flags, dict)
