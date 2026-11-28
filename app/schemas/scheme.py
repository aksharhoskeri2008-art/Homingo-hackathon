from typing import Any, Optional
from pydantic import BaseModel, Field


class SchemeUserInput(BaseModel):
    field: str = Field(..., description="Field identifier", examples=["shop_name"])
    type: str = Field(..., description="Field data type: integer, string, boolean, enum", examples=["string"])
    min: Optional[int] = Field(None, description="Minimum integer value if applicable", examples=[None])
    max: Optional[int] = Field(None, description="Maximum integer value if applicable", examples=[None])
    max_length: Optional[int] = Field(None, description="Maximum string length if applicable", examples=[80])
    allowed: Optional[list[str]] = Field(None, description="Allowed enum values if applicable", examples=[None])
    prompt_key: Optional[str] = Field(None, description="i18n translation key for prompt", examples=["prompt.shop_name"])


class SchemeCriterion(BaseModel):
    field: str = Field(..., description="Canonical field name", examples=["annual_income"])
    operator: str = Field(..., description="Comparison operator: <=, >=, ==, in", examples=["<="])
    value: Any = Field(..., description="Threshold or target value", examples=[150000])
    description: Optional[str] = Field(None, description="Human explanation of rule", examples=["Income must be under Rs 1.5 Lakh"])
    source: Optional[str] = Field(None, description="Data source: verified_vault, self_declared", examples=["verified_vault"])


class SchemeDefinitionOut(BaseModel):
    code: str = Field(..., description="Unique scheme identifier code", examples=["RATION_BPL"])
    name: str = Field(..., description="Human-readable scheme title", examples=["Karnataka Ration Card (BPL Priority)"])
    domain: str = Field(..., description="Domain classification (welfare, scholarship, shop, health)", examples=["welfare"])
    description: Optional[str] = Field(None, description="Scheme overview and benefits", examples=["Subsidized food grain distribution for BPL households."])
    required_docs: list[str] = Field(default_factory=list, description="List of required canonical document types", examples=[["aadhaar", "income"]])
    criteria: list[dict[str, Any]] = Field(default_factory=list, description="Eligibility criteria evaluation rules")
    user_inputs: Optional[list[Any]] = Field(None, description="Self-declared citizen input specifications or field names")
    note: Optional[str] = Field(None, description="Informational or legal disclaimer note")
