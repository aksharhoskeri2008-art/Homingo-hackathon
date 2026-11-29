import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.rate_limit import rate_limit
from app.core.security import get_current_citizen
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.citizen import CitizenCreate, CitizenOut, CitizenVaultOut, ConsentCreate, ConsentOut, VerifiedDocOut
from app.schemas.error import make_error_responses
from app.services.consent_service import record_consent
from app.services.vault_service import MAX_FILE_SIZE_BYTES, verify_and_store_document

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024  # 64 KB chunk size for streaming file uploads

router = APIRouter(prefix="/api/v1")


@router.post(
    "/citizens",
    response_model=CitizenOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new citizen profile",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(400, 409, 422, 429),
)
async def create_citizen(
    payload: CitizenCreate,
    db: AsyncSession = Depends(get_db),
) -> CitizenOut:
    # Enforce unique phone number
    existing_res = await db.execute(select(Citizen).where(Citizen.phone == payload.phone))
    if existing_res.scalars().first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Citizen with phone number '{payload.phone}' already exists",
        )

    citizen = Citizen(
        full_name=payload.full_name,
        phone=payload.phone,
        pincode=payload.pincode,
        preferred_lang=payload.preferred_lang,
    )
    db.add(citizen)
    try:
        await db.commit()
        await db.refresh(citizen)
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Citizen with phone number '{payload.phone}' already exists",
        ) from exc
    return CitizenOut.model_validate(citizen)


@router.post(
    "/citizens/{citizen_id}/consent",
    response_model=ConsentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record citizen consent for profile and document verification",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 404, 422, 429),
)
async def grant_consent(
    citizen_id: int,
    payload: ConsentCreate,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> ConsentOut:
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You cannot grant consent on behalf of another citizen",
        )

    consent = await record_consent(db, citizen_id=citizen_id, purpose=payload.purpose)
    return ConsentOut.model_validate(consent)


@router.post(
    "/documents/verify",
    response_model=VerifiedDocOut,
    summary="Upload and verify a citizen document",
    tags=["documents"],
    dependencies=[Depends(rate_limit("doc_verify", 10, 60, "citizen"))],
    responses=make_error_responses(400, 401, 403, 404, 409, 413, 422, 429, 500),
)
async def verify_document(
    citizen_id: int = Form(...),
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> VerifiedDocOut:
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only upload documents to your own vault",
        )

    file_content = bytearray()
    while chunk := await file.read(CHUNK_SIZE):
        file_content.extend(chunk)
        if len(file_content) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File size exceeds the maximum allowed limit of 5 MB ({MAX_FILE_SIZE_BYTES} bytes)",
            )
    file_bytes = bytes(file_content)
    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes)",
        )
    mime_type = file.content_type or "application/octet-stream"

    try:
        doc = await verify_and_store_document(
            db=db,
            citizen_id=citizen_id,
            doc_type=doc_type,
            file_bytes=file_bytes,
            mime_type=mime_type,
            filename=file.filename,
        )
    except ValueError as exc:
        err_msg = str(exc)
        if "not found" in err_msg.lower():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=err_msg) from exc
        if "concurrent" in err_msg.lower() or "conflict" in err_msg.lower():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=err_msg) from exc
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg) from exc
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent upload conflict detected for this document type. Please try again.",
        ) from exc
    except Exception as exc:
        logger.exception("Document verification failed unexpectedly: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Verification failed. Please try again.",
        ) from exc

    return VerifiedDocOut.model_validate(doc)


@router.get(
    "/citizens/{citizen_id}/vault",
    response_model=CitizenVaultOut,
    summary="Retrieve verified documents in citizen vault",
    tags=["citizens"],
    dependencies=[Depends(rate_limit("citizen_general", 120, 60, "citizen"))],
    responses=make_error_responses(401, 403, 404, 422, 429),
)
async def get_citizen_vault_endpoint(
    citizen_id: int,
    current_citizen: Citizen = Depends(get_current_citizen),
    db: AsyncSession = Depends(get_db),
) -> CitizenVaultOut:
    if current_citizen.id != citizen_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: You can only read your own vault",
        )

    query = (
        select(Citizen)
        .where(Citizen.id == citizen_id)
        .options(selectinload(Citizen.documents))
    )
    res = await db.execute(query)
    citizen = res.scalar_one_or_none()
    if citizen is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Citizen not found")

    verified_docs = [
        VerifiedDocOut.model_validate(d)
        for d in citizen.documents
        if (d.status in ("VERIFIED", "NEEDS_REVIEW", "PENDING") and getattr(d, "is_current", True))
    ]

    return CitizenVaultOut(
        citizen=CitizenOut.model_validate(citizen),
        documents=verified_docs,
        doc_ids=[d.id for d in verified_docs],
    )
