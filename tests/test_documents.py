import httpx
import pytest
from unittest.mock import AsyncMock, patch

from app.core.config import Settings
from app.core.security import generate_citizen_token
from app.db.seed import seed_database
from app.main import app
from app.services.doc_verifier import extract_document_fields


@pytest.mark.asyncio
async def test_citizen_document_verification_and_vault_reuse() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create Citizen matching mock document name "Aarav Gowda"
        citizen_payload = {
            "full_name": "Aarav Gowda",
            "phone": "9111223344",
            "pincode": "560001",
            "preferred_lang": "kn-IN",
        }
        res_citizen = await client.post("/api/v1/citizens", json=citizen_payload)
        assert res_citizen.status_code == 201
        citizen_data = res_citizen.json()
        citizen_id = citizen_data["id"]
        token = generate_citizen_token(citizen_id)
        headers = {"X-Citizen-Token": token}

        # 2. Upload and Verify Aadhaar with unique citizen file bytes
        aadhaar_bytes = b"\x89PNG\r\n\x1a\n_unique_aadhaar_" + str(citizen_id).encode()
        res_doc1 = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", aadhaar_bytes, "image/png")},
            headers=headers,
        )
        assert res_doc1.status_code == 200
        doc1_data = res_doc1.json()
        assert doc1_data["doc_type"] == "aadhaar"
        assert doc1_data["status"] == "VERIFIED"
        assert doc1_data["confidence"] >= 0.75
        assert doc1_data["source"] == "mock"
        assert isinstance(doc1_data["warnings"], list)
        assert "id_last4" in doc1_data["extracted_data"]

        # 3. Upload and Verify Income Certificate with unique citizen file bytes
        income_bytes = b"%PDF-1.4_unique_income_" + str(citizen_id).encode()
        res_doc2 = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": citizen_id, "doc_type": "income"},
            files={"file": ("income.pdf", income_bytes, "application/pdf")},
            headers=headers,
        )
        assert res_doc2.status_code == 200
        doc2_data = res_doc2.json()
        assert doc2_data["doc_type"] == "income"
        assert doc2_data["status"] == "VERIFIED"
        assert doc2_data["source"] == "mock"
        assert "annual_income" in doc2_data["extracted_data"]

        # 4. Retrieve Vault and Verify Document Reuse
        res_vault = await client.get(f"/api/v1/citizens/{citizen_id}/vault", headers=headers)
        assert res_vault.status_code == 200
        vault_data = res_vault.json()

        assert vault_data["citizen"]["id"] == citizen_id
        # Masked phone returned
        assert vault_data["citizen"]["phone"] == "91XXXXXX44"

        vault_docs = vault_data["documents"]
        assert len(vault_docs) == 2
        vault_types = {d["doc_type"] for d in vault_docs}
        assert "aadhaar" in vault_types
        assert "income" in vault_types
        for d in vault_docs:
            assert d["status"] == "VERIFIED"
            assert "source" in d
            assert "warnings" in d


@pytest.mark.asyncio
async def test_upload_validations_and_rejections() -> None:
    transport = httpx.ASGITransport(app=app)
    token = generate_citizen_token(1)
    headers = {"X-Citizen-Token": token}
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Invalid doc_type
        res_invalid_type = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": 1, "doc_type": "passport_unknown"},
            files={"file": ("passport.pdf", b"%PDF-test", "application/pdf")},
            headers=headers,
        )
        assert res_invalid_type.status_code == 400
        assert "Invalid doc_type" in res_invalid_type.json()["detail"]

        # 2. File exceeding 5 MB
        oversized_data = b"x" * (5 * 1024 * 1024 + 100)
        res_oversized = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": 1, "doc_type": "aadhaar"},
            files={"file": ("big.png", oversized_data, "image/png")},
            headers=headers,
        )
        assert res_oversized.status_code == 413
        assert "exceeds the maximum allowed limit of 5 MB" in res_oversized.json()["detail"]

        # 3. Disallowed file type
        res_disallowed = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": 1, "doc_type": "aadhaar"},
            files={"file": ("script.sh", b"echo hello", "text/x-shellscript")},
            headers=headers,
        )
        assert res_disallowed.status_code == 400
        assert "Only PDF, PNG, and JPEG" in res_disallowed.json()["detail"]


@pytest.mark.asyncio
async def test_duplicate_hash_fraud_detection() -> None:
    await seed_database()
    transport = httpx.ASGITransport(app=app)
    token1 = generate_citizen_token(1)
    token2 = generate_citizen_token(2)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        shared_file_bytes = b"%PDF-1.4 identical_lease_fraud_test_file"

        # Citizen 1 uploads document
        res1 = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": 1, "doc_type": "shop_lease"},
            files={"file": ("lease.pdf", shared_file_bytes, "application/pdf")},
            headers={"X-Citizen-Token": token1},
        )
        assert res1.status_code == 200

        # Citizen 2 uploads the EXACT same file
        res2 = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": 2, "doc_type": "shop_lease"},
            files={"file": ("lease.pdf", shared_file_bytes, "application/pdf")},
            headers={"X-Citizen-Token": token2},
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["status"] == "NEEDS_REVIEW"
        assert "internal_flags" not in data2
        assert any("This file needs officer verification" in w for w in data2["warnings"])
        # Must not expose other citizens' IDs or raw alert
        assert not any("Fraud/Duplicate Alert" in w for w in data2["warnings"])


@pytest.mark.asyncio
async def test_name_consistency_and_needs_review() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create a citizen whose registered name is "Ramesh Babu"
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Ramesh Babu",
                "phone": "9444332211",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)

        # Document has name "Aarav Gowda" which mismatches citizen "Ramesh Babu"
        unique_bytes = b"\x89PNG unique_aadhaar_for_ramesh_" + str(cid).encode()
        with patch("app.services.vault_service.extract_document_fields", new_callable=AsyncMock) as mock_extract:
            mock_extract.return_value = {
                "fields": {
                    "name": "Aarav Gowda",
                    "dob": "1990-05-15",
                    "address": "12, 1st Cross, Bengaluru",
                    "id_last4": "4321",
                },
                "confidence": 0.98,
                "is_legible": True,
                "warnings": [],
                "source": "mock",
            }
            res = await client.post(
                "/api/v1/documents/verify",
                data={"citizen_id": cid, "doc_type": "aadhaar"},
                files={"file": ("aadhaar.png", unique_bytes, "image/png")},
                headers={"X-Citizen-Token": token},
            )
        assert res.status_code == 200
        doc_data = res.json()
        # Name similarity between "Aarav Gowda" and "Ramesh Babu" is < 0.85 -> flagged
        assert doc_data["status"] == "NEEDS_REVIEW"
        assert any("Name mismatch" in w for w in doc_data["warnings"])


@pytest.mark.asyncio
async def test_document_history_not_overwritten_by_pending() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Create citizen "Aarav Gowda" so name matches mock
        c_res = await client.post(
            "/api/v1/citizens",
            json={
                "full_name": "Aarav Gowda",
                "phone": "9555667788",
                "pincode": "560001",
                "preferred_lang": "kn-IN",
            },
        )
        cid = c_res.json()["id"]
        token = generate_citizen_token(cid)
        headers = {"X-Citizen-Token": token}

        # 1. Initial successful upload with unique bytes -> status is VERIFIED
        unique_good_bytes = b"\x89PNG unique_good_bytes_" + str(cid).encode()
        res_v = await client.post(
            "/api/v1/documents/verify",
            data={"citizen_id": cid, "doc_type": "aadhaar"},
            files={"file": ("aadhaar.png", unique_good_bytes, "image/png")},
            headers=headers,
        )
        assert res_v.status_code == 200
        assert res_v.json()["status"] == "VERIFIED"
        verified_id = res_v.json()["id"]

        # 2. Re-upload with simulated real-mode extraction failure returning PENDING
        unique_fail_bytes = b"\x89PNG unique_fail_bytes_" + str(cid).encode()
        with patch(
            "app.services.vault_service.extract_document_fields",
            return_value={"fields": {}, "confidence": 0.0, "is_legible": False, "warnings": ["Blurry image"], "source": "live"},
        ):
            res_fail = await client.post(
                "/api/v1/documents/verify",
                data={"citizen_id": cid, "doc_type": "aadhaar"},
                files={"file": ("aadhaar.png", unique_fail_bytes, "image/png")},
                headers=headers,
            )
            assert res_fail.status_code == 200
            failed_doc = res_fail.json()
            assert failed_doc["status"] == "PENDING"
            assert failed_doc["is_current"] is False

        # 3. Verify vault still retains the original VERIFIED document
        vault_res = await client.get(f"/api/v1/citizens/{cid}/vault", headers=headers)
        assert vault_res.status_code == 200
        vault_docs = vault_res.json()["documents"]
        assert len(vault_docs) == 1
        assert vault_docs[0]["id"] == verified_id
        assert vault_docs[0]["status"] == "VERIFIED"


@pytest.mark.asyncio
async def test_real_mode_never_fabricates_mock_data() -> None:
    dummy_settings = Settings(
        GEMINI_API_KEY="",
        DEMO_MODE=False,
        MOCK_VOICE=False,
        OFFICER_API_KEY="custom-prod-officer-key-12345",
        CITIZEN_TOKEN_SECRET="custom-prod-citizen-secret-12345",
    )

    with patch("app.services.doc_verifier.get_settings", return_value=dummy_settings):
        result = await extract_document_fields(
            file_bytes=b"%PDF-1.4 test",
            mime_type="application/pdf",
            doc_type="income",
        )
        assert result["fields"] == {}
        assert result["confidence"] == 0.0
        assert result["is_legible"] is False
        assert result["source"] == "live"
        assert any("Extraction failed in real mode" in w for w in result["warnings"])
