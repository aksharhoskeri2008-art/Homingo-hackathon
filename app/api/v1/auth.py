from abc import ABC, abstractmethod
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import global_rate_limiter, rate_limit
from app.core.security import generate_citizen_token
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.error import make_error_responses

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class OTPProvider(ABC):
    @abstractmethod
    def verify_otp(self, phone: str, otp: str) -> bool:
        """Verify the given OTP for the specified phone number."""
        pass


class DemoOTPProvider(OTPProvider):
    def verify_otp(self, phone: str, otp: str) -> bool:
        return otp == "123456"


class RealSMSOTPProvider(OTPProvider):
    def verify_otp(self, phone: str, otp: str) -> bool:
        raise NotImplementedError("Real SMS OTP verification is not configured or implemented")


def get_otp_provider() -> OTPProvider:
    settings = get_settings()
    if settings.DEMO_MODE:
        return DemoOTPProvider()
    return RealSMSOTPProvider()


class LoginRequest(BaseModel):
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


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Authenticate citizen using phone and OTP",
    tags=["auth"],
    dependencies=[
        Depends(rate_limit("login_ip", 5, 60, "ip")),
        Depends(rate_limit("login_phone", 5, 60, "phone")),
    ],
    responses=make_error_responses(400, 401, 422, 429, 501),
)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    # 1. Check if phone is locked due to repeated brute-force failed logins
    remaining_lock = global_rate_limiter.check_phone_lockout(payload.phone)
    if remaining_lock is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Account temporarily locked for {remaining_lock} seconds.",
            headers={"Retry-After": str(remaining_lock)},
        )

    otp_provider = get_otp_provider()

    # Look up citizen by phone
    res = await db.execute(
        select(Citizen).where(Citizen.phone == payload.phone).order_by(Citizen.id.asc())
    )
    citizen = res.scalars().first()

    # Verify OTP using the active provider
    try:
        otp_valid = otp_provider.verify_otp(payload.phone, payload.otp)
    except NotImplementedError as exc:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Real SMS OTP provider is not implemented",
        ) from exc

    # Return the exact same 401 whether the phone is unknown or the OTP is wrong (no phone enumeration)
    if citizen is None or not otp_valid:
        global_rate_limiter.record_failed_login(payload.phone)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or OTP",
        )

    # Clear lockout counters upon successful login
    global_rate_limiter.record_successful_login(payload.phone)

    token = generate_citizen_token(citizen.id)
    return LoginResponse(
        token=token,
        citizen_id=citizen.id,
        token_type="bearer",
    )
