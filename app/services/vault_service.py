from datetime import datetime, timezone
import difflib
import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Citizen, VerifiedDocument
from app.schemas.vault_fields import CANONICAL_DOC_SCHEMAS
from app.services.doc_verifier import extract_document_fields

ALLOWED_MIME_TYPES = {
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/jpg",
}
MIME_MAGIC_MAP = {
    "application/pdf": [b"%PDF"],
    "image/png": [b"\x89PNG"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/jpg": [b"\xff\xd8\xff"],
}
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
NAME_SIMILARITY_THRESHOLD = 0.85


async def verify_and_store_document(
    db: AsyncSession,
    citizen_id: int,
    doc_type: str,
    file_bytes: bytes,
    mime_type: str,
) -> VerifiedDocument:
    # 1. Validate citizen existence
    citizen_res = await db.execute(select(Citizen).where(Citizen.id == citizen_id))
    citizen = citizen_res.scalar_one_or_none()
    if citizen is None:
        raise ValueError(f"Citizen with id {citizen_id} not found")

    # 2. Validate doc_type against canonical list
    if doc_type not in CANONICAL_DOC_SCHEMAS:
        raise ValueError(
            f"Invalid doc_type '{doc_type}'. Allowed types: {sorted(list(CANONICAL_DOC_SCHEMAS.keys()))}"
        )

    # 3. Validate file size (max 5 MB) and content
    if len(file_bytes) == 0:
        raise ValueError("Uploaded file is empty (0 bytes)")
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File size ({len(file_bytes)} bytes) exceeds the maximum allowed limit of 5 MB (5242880 bytes)"
        )

    # 4. Validate allowed file format and require magic bytes to match declared MIME type
    cleaned_mime = mime_type.lower().split(";")[0].strip()
    if cleaned_mime not in MIME_MAGIC_MAP:
        raise ValueError(
            f"Unsupported file type '{mime_type}'. Only PDF, PNG, and JPEG files are permitted."
        )

    expected_magic = MIME_MAGIC_MAP[cleaned_mime]
    if not any(file_bytes.startswith(magic) for magic in expected_magic):
        raise ValueError(
            f"File content does not match declared MIME type '{mime_type}' (invalid magic bytes)."
        )

    # 5. Compute SHA-256 hash (never store raw file bytes)
    doc_hash = hashlib.sha256(file_bytes).hexdigest()

    warnings: list[str] = []
    internal_flags: dict[str, Any] = {}

    # 6. Fraud detection: Check if same doc_hash was uploaded by another citizen
    dup_res = await db.execute(
        select(VerifiedDocument).where(
            VerifiedDocument.doc_hash == doc_hash,
            VerifiedDocument.citizen_id != citizen_id,
        )
    )
    duplicate_docs = dup_res.scalars().all()
    has_duplicate_citizen = False
    if duplicate_docs:
        has_duplicate_citizen = True
        other_ids = sorted(list({d.citizen_id for d in duplicate_docs}))
        warnings.append("This file needs officer verification")
        internal_flags["duplicate_file"] = {
            "hash_prefix": doc_hash[:10],
            "other_citizen_ids": other_ids,
        }

    # 7. Extract fields via Gemini or explicit DEMO_MODE
    extraction = await extract_document_fields(
        file_bytes=file_bytes,
        mime_type=cleaned_mime,
        doc_type=doc_type,
    )

    extracted_fields = extraction.get("fields") or {}
    confidence = float(extraction.get("confidence", 0.0))
    is_legible = bool(extraction.get("is_legible", False))
    source = extraction.get("source", "live")
    for w in extraction.get("warnings", []):
        warnings.append(w)

    is_extracted = confidence >= 0.75 and is_legible and len(extracted_fields) > 0
    status = "VERIFIED" if is_extracted else "PENDING"

    # 8. Cross-document consistency checks: fuzzy match name across docs and profile
    if is_extracted and doc_type in ("aadhaar", "income", "marksheet"):
        new_name = extracted_fields.get("name")
        if new_name and isinstance(new_name, str):
            clean_new = new_name.strip().lower()

            # Compare against citizen full_name
            profile_sim = difflib.SequenceMatcher(
                None, clean_new, citizen.full_name.strip().lower()
            ).ratio()
            if profile_sim < NAME_SIMILARITY_THRESHOLD:
                warnings.append(
                    f"Name mismatch between {doc_type} ('{new_name}') and citizen profile ('{citizen.full_name}'): "
                    f"similarity {profile_sim:.2f} < {NAME_SIMILARITY_THRESHOLD}"
                )
                status = "NEEDS_REVIEW"

            # Compare against other active verified documents with a name
            other_docs_res = await db.execute(
                select(VerifiedDocument).where(
                    VerifiedDocument.citizen_id == citizen_id,
                    VerifiedDocument.is_current == True,
                    VerifiedDocument.doc_type != doc_type,
                    VerifiedDocument.doc_type.in_(["aadhaar", "income", "marksheet"]),
                )
            )
            for other_doc in other_docs_res.scalars().all():
                other_name = (other_doc.extracted_data or {}).get("name")
                if other_name and isinstance(other_name, str):
                    doc_sim = difflib.SequenceMatcher(
                        None, clean_new, other_name.strip().lower()
                    ).ratio()
                    if doc_sim < NAME_SIMILARITY_THRESHOLD:
                        warnings.append(
                            f"Name mismatch between {doc_type} ('{new_name}') and {other_doc.doc_type} ('{other_name}'): "
                            f"similarity {doc_sim:.2f} < {NAME_SIMILARITY_THRESHOLD}"
                        )
                        status = "NEEDS_REVIEW"

    if has_duplicate_citizen:
        status = "NEEDS_REVIEW"

    now = datetime.now(timezone.utc)
    verified_at = now if status == "VERIFIED" else None

    # 9. Document history and versioning:
    # On re-upload: do not overwrite a VERIFIED doc with a PENDING one; store a superseded version row.
    curr_res = await db.execute(
        select(VerifiedDocument).where(
            VerifiedDocument.citizen_id == citizen_id,
            VerifiedDocument.doc_type == doc_type,
            VerifiedDocument.is_current == True,
        )
    )
    existing_doc = curr_res.scalar_one_or_none()

    if existing_doc is None:
        # First upload
        doc = VerifiedDocument(
            citizen_id=citizen_id,
            doc_type=doc_type,
            doc_hash=doc_hash,
            extracted_data=extracted_fields,
            confidence=confidence,
            status=status,
            source=source,
            warnings=warnings,
            internal_flags=internal_flags,
            is_current=True,
            verified_at=verified_at,
        )
        db.add(doc)
    elif existing_doc.status == "VERIFIED" and status in ("PENDING", "NEEDS_REVIEW"):
        # Keep old VERIFIED row as is_current=True and store new attempt as is_current=False with its own status
        warnings.append(f"Re-upload resulted in {status}: preserved existing VERIFIED document.")
        doc = VerifiedDocument(
            citizen_id=citizen_id,
            doc_type=doc_type,
            doc_hash=doc_hash,
            extracted_data=extracted_fields,
            confidence=confidence,
            status=status,
            source=source,
            warnings=warnings,
            internal_flags=internal_flags,
            is_current=False,
            verified_at=None,
        )
        db.add(doc)
    else:
        # New upload is VERIFIED, or previous was not VERIFIED:
        # Mark existing row as superseded and record new current row
        existing_doc.is_current = False
        existing_doc.status = "SUPERSEDED"

        doc = VerifiedDocument(
            citizen_id=citizen_id,
            doc_type=doc_type,
            doc_hash=doc_hash,
            extracted_data=extracted_fields,
            confidence=confidence,
            status=status,
            source=source,
            warnings=warnings,
            internal_flags=internal_flags,
            is_current=True,
            verified_at=verified_at,
        )
        db.add(doc)

    try:
        await db.commit()
        await db.refresh(doc)
    except IntegrityError as exc:
        await db.rollback()
        raise ValueError(
            "Concurrent upload conflict detected for this document type. Please try again."
        ) from exc
    return doc


async def get_citizen_vault(
    db: AsyncSession,
    citizen_id: int,
) -> dict[str, Any]:
    query = (
        select(VerifiedDocument)
        .where(
            VerifiedDocument.citizen_id == citizen_id,
            VerifiedDocument.is_current == True,
            VerifiedDocument.status == "VERIFIED",
        )
        .order_by(VerifiedDocument.id.asc())
    )
    result = await db.execute(query)
    docs = result.scalars().all()

    verified_profile: dict[str, Any] = {}
    doc_ids: list[int] = []
    documents: list[dict[str, Any]] = []

    for doc in docs:
        doc_ids.append(doc.id)
        if isinstance(doc.extracted_data, dict):
            verified_profile.update(doc.extracted_data)
        documents.append({
            "id": doc.id,
            "doc_type": doc.doc_type,
            "doc_hash": doc.doc_hash,
            "extracted_data": doc.extracted_data,
            "confidence": doc.confidence,
            "status": doc.status,
            "source": getattr(doc, "source", "live"),
            "warnings": getattr(doc, "warnings", []),
            "is_current": getattr(doc, "is_current", True),
            "verified_at": doc.verified_at.isoformat() if doc.verified_at else None,
        })

    return {
        "citizen_id": citizen_id,
        "verified_profile": verified_profile,
        "documents": documents,
        "doc_ids": doc_ids,
    }
