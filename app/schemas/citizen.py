from datetime import datetime
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

DocType = Literal["aadhaar", "income", "caste", "domicile", "marksheet", "shop_lease"]
DocStatus = Literal["VERIFIED", "PENDING", "REJECTED", "NEEDS_REVIEW", "SUPERSEDED"]

SUPPORTED_LANGUAGES = {"en", "hi", "kn", "ta", "te"}
INDIAN_PHONE_REGEX = re.compile(r"^(?:\+91)?[6-9]\d{9}$")
PINCODE_REGEX = re.compile(r"^\d{6}$")


class CitizenCreate(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=100, examples=["Aarav Gowda"])
    phone: str = Field(..., pattern=r"^(?:\+91)?[6-9]\d{9}$", description="Indian 10-digit mobile number", examples=["9876543210"])
    pincode: str = Field(..., pattern=r"^\d{6}$", description="6-digit postal pincode", examples=["560001"])
    preferred_lang: str = Field(default="en", description="Preferred language code (en, hi, kn, ta, te)", examples=["kn"])

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = v.strip().replace(" ", "").replace("-", "")
        if not INDIAN_PHONE_REGEX.match(cleaned):
            raise ValueError(
                f"Invalid Indian mobile phone '{v}'. Must be a 10-digit number starting with 6-9 (optional +91)."
            )
        return cleaned

    @field_validator("pincode")
    @classmethod
    def validate_pincode(cls, v: str) -> str:
        cleaned = v.strip()
        if not PINCODE_REGEX.match(cleaned):
            raise ValueError(f"Invalid pincode '{v}'. Must be exactly 6 digits.")
        return cleaned

    @field_validator("preferred_lang")
    @classmethod
    def validate_preferred_lang(cls, v: str) -> str:
        cleaned = v.strip().lower()
        base_lang = cleaned.split("-")[0].split("_")[0]
        if base_lang not in SUPPORTED_LANGUAGES:
            raise ValueError(
                f"Unsupported preferred_lang '{v}'. Supported languages: {sorted(list(SUPPORTED_LANGUAGES))}"
            )
        return v


class CitizenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str
    pincode: str
    preferred_lang: str
    created_at: datetime

    @field_serializer("phone")
    def mask_phone_number(self, phone: str) -> str:
        # Mask PII: keep only first 2 and last 2 digits, masking middle with XXXXXX
        if len(phone) >= 10:
            return phone[:2] + "XXXXXX" + phone[-2:]
        return "XXXXXX"


class VerifiedDocOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int = Field(..., description="Unique document ID in vault", examples=[101])
    citizen_id: int = Field(..., description="ID of citizen who owns the document", examples=[1])
    doc_type: DocType = Field(..., description="Canonical document type", examples=["income"])
    doc_hash: str = Field(..., description="SHA-256 fingerprint of the uploaded file binary", examples=["e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"])
    extracted_data: dict[str, Any] = Field(
        ...,
        description="Structured key-value fields extracted from document OCR",
        examples=[{"annual_income": 120000, "state": "Karnataka", "applicant_name": "Aarav Gowda"}],
    )
    confidence: float = Field(..., description="Extraction confidence score from 0.0 to 1.0", examples=[0.95])
    status: DocStatus = Field(..., description="Verification status (VERIFIED, NEEDS_REVIEW, REJECTED)", examples=["VERIFIED"])
    source: str = Field("live", description="Extraction engine (mock, live)", examples=["live"])
    warnings: list[str] = Field(default_factory=list, description="Quality or name matching warnings", examples=[[]])
    is_current: bool = Field(True, description="Whether this is the active record for this doc_type", examples=[True])
    verified_at: Optional[datetime] = Field(None, description="Timestamp when verification succeeded", examples=["2026-11-26T04:00:00Z"])


class OfficerDocumentOut(VerifiedDocOut):
    internal_flags: dict[str, Any] = Field(default_factory=dict)


class CitizenVaultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citizen: CitizenOut
    documents: list[VerifiedDocOut] = Field(default_factory=list)
    doc_ids: list[int] = Field(default_factory=list, description="IDs of documents in vault")

    @model_validator(mode="before")
    @classmethod
    def normalize_citizen_obj(cls, data: Any) -> Any:
        if hasattr(data, "full_name") and hasattr(data, "documents"):
            docs = getattr(data, "documents", [])
            doc_ids = [
                getattr(d, "id", None) or (d.get("id") if isinstance(d, dict) else None)
                for d in docs
            ]
            return {
                "citizen": data,
                "documents": docs,
                "doc_ids": [i for i in doc_ids if i is not None],
            }
        if isinstance(data, dict):
            docs = data.get("documents", [])
            doc_ids = data.get("doc_ids") or [
                getattr(d, "id", None) or (d.get("id") if isinstance(d, dict) else None)
                for d in docs
            ]
            data["doc_ids"] = [i for i in doc_ids if i is not None]
            return data
        return data


class ConsentCreate(BaseModel):
    purpose: str = Field(..., min_length=1, max_length=100)


class ConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    citizen_id: int
    purpose: str
    created_at: datetime
