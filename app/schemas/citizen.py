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
    full_name: str = Field(..., min_length=1, max_length=255)
    phone: str = Field(...)
    pincode: str = Field(...)
    preferred_lang: str = Field(default="en")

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

    id: int
    citizen_id: int
    doc_type: DocType
    doc_hash: str
    extracted_data: dict[str, Any]
    confidence: float
    status: DocStatus
    source: str = "live"
    warnings: list[str] = Field(default_factory=list)
    is_current: bool = True
    verified_at: Optional[datetime] = None


class OfficerDocumentOut(VerifiedDocOut):
    internal_flags: dict[str, Any] = Field(default_factory=dict)


class CitizenVaultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citizen: CitizenOut
    documents: list[VerifiedDocOut] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def normalize_citizen_obj(cls, data: Any) -> Any:
        if hasattr(data, "full_name") and hasattr(data, "documents"):
            return {
                "citizen": data,
                "documents": getattr(data, "documents", []),
            }
        return data


class ConsentCreate(BaseModel):
    purpose: str = Field(..., min_length=1, max_length=100)


class ConsentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    citizen_id: int
    purpose: str
    created_at: datetime
