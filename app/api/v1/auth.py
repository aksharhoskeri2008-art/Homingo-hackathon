from abc import ABC, abstractmethod
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import generate_citizen_token
from app.db.session import get_db
from app.models.entities import Citizen

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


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
    phone: str = Field(..., min_length=10, max_length=20)
    otp: str = Field(..., min_length=4, max_length=10)


class LoginResponse(BaseModel):
    token: str
    citizen_id: int
    token_type: str = "bearer"


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or OTP",
        )

    token = generate_citizen_token(citizen.id)
    return LoginResponse(
        token=token,
        citizen_id=citizen.id,
        token_type="bearer",
    )
