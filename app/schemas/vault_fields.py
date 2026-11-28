from typing import Any, Optional, Union
from pydantic import BaseModel, Field


class AadhaarVaultFields(BaseModel):
    name: str = Field(..., description="Full legal name of the citizen")
    dob: str = Field(..., description="Date of birth in YYYY-MM-DD format")
    address: str = Field(..., description="Full residential address")
    id_last4: str = Field(..., min_length=4, max_length=4, description="Last 4 digits of Aadhaar UID")
    state: Optional[str] = Field(None, description="State of residence")
    pincode: Optional[str] = Field(None, description="6-digit postal code")
    gender: Optional[str] = Field(None, description="Gender (M/F/O)")


class IncomeVaultFields(BaseModel):
    annual_income: Union[int, float] = Field(..., ge=0, description="Annual household income in INR")
    issue_date: Optional[str] = Field(None, description="Date of certificate issuance in YYYY-MM-DD")
    valid_till: Optional[str] = Field(None, description="Certificate validity expiration date in YYYY-MM-DD")
    issue_year: Optional[int] = Field(None, description="Year of certificate issuance")
    issuer: Optional[str] = Field(None, description="Designation of issuing authority")
    certificate_no: Optional[str] = Field(None, description="Unique certificate registration number")


class CasteVaultFields(BaseModel):
    category: str = Field(..., description="Reservation category (e.g. SC, ST, OBC, GENERAL)")
    certificate_no: Optional[str] = Field(None, description="Unique certificate registration number")
    issue_date: Optional[str] = Field(None, description="Date of certificate issuance in YYYY-MM-DD")
    valid_till: Optional[str] = Field(None, description="Validity expiration date in YYYY-MM-DD")


class DomicileVaultFields(BaseModel):
    state: str = Field(..., description="State of permanent domicile")
    years_resident: int = Field(..., ge=0, description="Total continuous years resident in state")
    address: Optional[str] = Field(None, description="Full residential domicile address")
    certificate_no: Optional[str] = Field(None, description="Unique certificate registration number")
    issue_date: Optional[str] = Field(None, description="Date of certificate issuance in YYYY-MM-DD")
    valid_till: Optional[str] = Field(None, description="Validity expiration date in YYYY-MM-DD")


class MarksheetVaultFields(BaseModel):
    percentage: float = Field(..., ge=0.0, le=100.0, description="Academic aggregate percentage")
    course: str = Field(..., description="Course or examination title")
    year: int = Field(..., description="Year of passing")
    institution: Optional[str] = Field(None, description="School, college or university name")
    roll_number: Optional[str] = Field(None, description="Candidate roll or registration number")
    board: Optional[str] = Field(None, description="Educational examination board")


class ShopLeaseVaultFields(BaseModel):
    shop_address: str = Field(..., description="Physical business address of the shop")
    area_sqft: Union[int, float] = Field(..., gt=0, description="Carpet/super area in square feet")
    owner_name: str = Field(..., description="Legal owner or lessor name")
    shop_name: Optional[str] = Field(None, description="Trade name of commercial enterprise")
    commercial_tax_no: Optional[str] = Field(None, description="GST or commercial tax identification")
    property_id: Optional[str] = Field(None, description="Municipal property identification number")
    issue_date: Optional[str] = Field(None, description="Lease agreement start/registration date")
    valid_till: Optional[str] = Field(None, description="Lease agreement expiration date")


CANONICAL_DOC_SCHEMAS: dict[str, type[BaseModel]] = {
    "aadhaar": AadhaarVaultFields,
    "income": IncomeVaultFields,
    "caste": CasteVaultFields,
    "domicile": DomicileVaultFields,
    "marksheet": MarksheetVaultFields,
    "shop_lease": ShopLeaseVaultFields,
}

# Explicit definition of field names, expected python types, and required status
DOC_FIELD_DEFINITIONS: dict[str, dict[str, dict[str, Any]]] = {
    "aadhaar": {
        "name": {"type": str, "required": True},
        "dob": {"type": str, "required": True},
        "address": {"type": str, "required": True},
        "id_last4": {"type": str, "required": True},
        "state": {"type": str, "required": False},
        "pincode": {"type": str, "required": False},
        "gender": {"type": str, "required": False},
    },
    "income": {
        "annual_income": {"type": (int, float), "required": True},
        "issue_date": {"type": str, "required": False},
        "valid_till": {"type": str, "required": False},
        "issue_year": {"type": int, "required": False},
        "issuer": {"type": str, "required": False},
        "certificate_no": {"type": str, "required": False},
    },
    "caste": {
        "category": {"type": str, "required": True},
        "certificate_no": {"type": str, "required": False},
        "issue_date": {"type": str, "required": False},
        "valid_till": {"type": str, "required": False},
    },
    "domicile": {
        "state": {"type": str, "required": True},
        "years_resident": {"type": int, "required": True},
        "address": {"type": str, "required": False},
        "certificate_no": {"type": str, "required": False},
        "issue_date": {"type": str, "required": False},
        "valid_till": {"type": str, "required": False},
    },
    "marksheet": {
        "percentage": {"type": float, "required": True},
        "course": {"type": str, "required": True},
        "year": {"type": int, "required": True},
        "institution": {"type": str, "required": False},
        "roll_number": {"type": str, "required": False},
        "board": {"type": str, "required": False},
    },
    "shop_lease": {
        "shop_address": {"type": str, "required": True},
        "area_sqft": {"type": (int, float), "required": True},
        "owner_name": {"type": str, "required": True},
        "shop_name": {"type": str, "required": False},
        "commercial_tax_no": {"type": str, "required": False},
        "property_id": {"type": str, "required": False},
        "issue_date": {"type": str, "required": False},
        "valid_till": {"type": str, "required": False},
    },
}

CANONICAL_REQUIRED_FIELDS: dict[str, list[str]] = {
    doc_type: [field for field, spec in fields.items() if spec["required"]]
    for doc_type, fields in DOC_FIELD_DEFINITIONS.items()
}

CANONICAL_ALL_FIELDS: dict[str, list[str]] = {
    doc_type: list(fields.keys())
    for doc_type, fields in DOC_FIELD_DEFINITIONS.items()
}

# Derived / virtual fields supported in rule evaluation (e.g. calculated from dob, or self-declared user inputs)
DERIVED_FIELDS: set[str] = {"age", "employee_count", "commercial_zone"}

# Field precedence across document types: which document owns which field in verified_profile
FIELD_PRECEDENCE: dict[str, list[str]] = {
    "name": ["aadhaar", "shop_lease"],
    "dob": ["aadhaar"],
    "address": ["aadhaar", "domicile"],
    "pincode": ["aadhaar"],
    "id_last4": ["aadhaar"],
    "gender": ["aadhaar"],
    "state": ["domicile", "aadhaar"],
    "years_resident": ["domicile"],
    "annual_income": ["income"],
    "issue_year": ["income"],
    "issuer": ["income"],
    "shop_address": ["shop_lease"],
    "area_sqft": ["shop_lease"],
    "owner_name": ["shop_lease"],
    "shop_name": ["shop_lease"],
    "commercial_tax_no": ["shop_lease"],
    "property_id": ["shop_lease"],
    "percentage": ["marksheet"],
    "course": ["marksheet"],
    "year": ["marksheet"],
    "institution": ["marksheet"],
    "roll_number": ["marksheet"],
    "board": ["marksheet"],
    "category": ["caste"],
}


def get_all_canonical_fields() -> set[str]:
    fields: set[str] = set(DERIVED_FIELDS)
    for doc_fields in CANONICAL_ALL_FIELDS.values():
        fields.update(doc_fields)
    return fields


ALL_CANONICAL_FIELDS: set[str] = get_all_canonical_fields()
