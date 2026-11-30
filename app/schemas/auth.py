from typing import Optional
from pydantic import BaseModel, Field


class OTPRequest(BaseModel):
    phone: str = Field(
        ...,
        pattern=r"^(?:\+91)?[6-9]\d{9}$",
        description="Citizen Indian mobile phone number (10 digits starting with 6-9, optional +91)",
        examples=["9876543210"],
    )


class OTPRequestResponse(BaseModel):
    status: str = Field(
        "sent",
        description="OTP dispatch status",
        examples=["sent"],
    )


class OTPVerifyRequest(BaseModel):
    phone: str = Field(
        ...,
        pattern=r"^(?:\+91)?[6-9]\d{9}$",
        description="Citizen registered Indian mobile phone number",
        examples=["9876543210"],
    )
    otp: str = Field(
        ...,
        min_length=4,
        max_length=10,
        description="One-time password (fixed to '123456' in demo mode)",
        examples=["123456"],
    )


class LoginRequest(OTPVerifyRequest):
    pass


class LoginResponse(BaseModel):
    token: str = Field(
        ...,
        description="Cryptographically signed citizen JWT bearer token",
        examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwicGhvbmUiOiI5ODc2NTQzMjEwIiwiZXhwIjoxNzA5MDAzNjAwfQ.xyz"],
    )
    citizen_id: int = Field(
        ...,
        description="Unique ID of the authenticated citizen profile",
        examples=[1],
    )
    token_type: str = Field(
        "bearer",
        description="Authentication token type",
        examples=["bearer"],
    )
    name: Optional[str] = Field(
        None,
        description="Full legal name of the authenticated citizen",
        examples=["Aarav Gowda"],
    )
    phone: Optional[str] = Field(
        None,
        description="Registered Indian mobile phone number",
        examples=["9876543210"],
    )
    preferred_lang: Optional[str] = Field(
        None,
        description="Preferred language code (en, hi, kn, etc.)",
        examples=["kn"],
    )
    expires_at: Optional[str] = Field(
        None,
        description="ISO 8601 UTC timestamp when the session token expires",
        examples=["2026-11-30T10:00:00+00:00"],
    )
