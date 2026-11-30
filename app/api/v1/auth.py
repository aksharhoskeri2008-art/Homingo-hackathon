from abc import ABC, abstractmethod
import logging
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.rate_limit import get_client_ip, global_rate_limiter, rate_limit
from app.core.security import generate_citizen_token_with_expiry
from app.db.session import get_db
from app.models.entities import Citizen
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    OTPRequest,
    OTPRequestResponse,
    OTPVerifyRequest,
)
from app.schemas.error import make_error_responses

# Re-export schemas for backwards compatibility
__all__ = [
    "OTPProvider",
    "DemoOTPProvider",
    "RealSMSOTPProvider",
    "get_otp_provider",
    "OTPRequest",
    "OTPRequestResponse",
    "OTPVerifyRequest",
    "LoginRequest",
    "LoginResponse",
    "perform_citizen_login",
    "router",
]

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class OTPProvider(ABC):
    @abstractmethod
    def send_otp(self, phone: str) -> bool:
        """Send a one-time password to the specified phone number."""
        pass

    @abstractmethod
    def verify_otp(self, phone: str, otp: str) -> bool:
        """Verify the given OTP for the specified phone number."""
        pass


class DemoOTPProvider(OTPProvider):
    def send_otp(self, phone: str) -> bool:
        # In demo mode, does nothing; OTP is fixed to '123456'
        return True

    def verify_otp(self, phone: str, otp: str) -> bool:
        return otp == "123456"


class RealSMSOTPProvider(OTPProvider):
    def send_otp(self, phone: str) -> bool:
        raise NotImplementedError("Real SMS OTP sending is not configured or implemented")

    def verify_otp(self, phone: str, otp: str) -> bool:
        raise NotImplementedError("Real SMS OTP verification is not configured or implemented")


def get_otp_provider() -> OTPProvider:
    settings = get_settings()
    if settings.DEMO_MODE:
        return DemoOTPProvider()
    return RealSMSOTPProvider()


logger = logging.getLogger(__name__)


async def perform_citizen_login(
    payload: OTPVerifyRequest | LoginRequest,
    request: Request,
    db: AsyncSession,
) -> LoginResponse:
    """Core citizen authentication logic shared between /login and /otp/verify."""
    settings = get_settings()
    client_ip = get_client_ip(request, trust_proxy=settings.TRUST_PROXY)
    phone = payload.phone.strip()
    ip_key = f"ip:{client_ip}"
    phone_key = f"phone:{phone}"

    if settings.RATE_LIMIT_ENABLED:
        # 1. Check phone lockout (5 failed attempts in 10 minutes -> 5 minutes lockout)
        remaining_lock = global_rate_limiter.check_phone_lockout(phone)
        if remaining_lock is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed login attempts. Account temporarily locked for {remaining_lock} seconds.",
                headers={"Retry-After": str(remaining_lock)},
            )

        # 2. Check 5-per-minute IP failed attempts limit (IP failure lockout)
        allowed_ip_fail, _, retry_ip_fail = global_rate_limiter.check_limit(
            name="login_failed_ip",
            key=ip_key,
            limit=5,
            window_seconds=60,
        )
        if not allowed_ip_fail:
            logger.warning(
                "Rate limit exceeded: limiter='login_ip', key='%s', limit=5/60s, retry_after=%ds",
                ip_key,
                retry_ip_fail,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for login_ip. Please retry after {retry_ip_fail} seconds.",
                headers={"Retry-After": str(retry_ip_fail)},
            )

        # 3. Check 5-per-minute per-phone failed attempts limit
        allowed_phone_fail, _, retry_phone_fail = global_rate_limiter.check_limit(
            name="login_failed_phone",
            key=phone_key,
            limit=5,
            window_seconds=60,
        )
        if not allowed_phone_fail:
            logger.warning(
                "Rate limit exceeded: limiter='login_phone', key='%s', limit=5/60s, retry_after=%ds",
                phone_key,
                retry_phone_fail,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for login_phone. Please retry after {retry_phone_fail} seconds.",
                headers={"Retry-After": str(retry_phone_fail)},
            )

        # 4. Check generous successful logins cap: 30 per minute per IP
        allowed_ip_succ, _, retry_ip_succ = global_rate_limiter.check_limit(
            name="login_success_ip",
            key=ip_key,
            limit=30,
            window_seconds=60,
        )
        if not allowed_ip_succ:
            logger.warning(
                "Rate limit exceeded: limiter='login_ip', key='%s', limit=30/60s, retry_after=%ds",
                ip_key,
                retry_ip_succ,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for login_ip. Please retry after {retry_ip_succ} seconds.",
                headers={"Retry-After": str(retry_ip_succ)},
            )

        # 5. Check generous successful logins cap: 10 per minute per phone
        allowed_phone_succ, _, retry_phone_succ = global_rate_limiter.check_limit(
            name="login_success_phone",
            key=phone_key,
            limit=10,
            window_seconds=60,
        )
        if not allowed_phone_succ:
            logger.warning(
                "Rate limit exceeded: limiter='login_phone', key='%s', limit=10/60s, retry_after=%ds",
                phone_key,
                retry_phone_succ,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for login_phone. Please retry after {retry_phone_succ} seconds.",
                headers={"Retry-After": str(retry_phone_succ)},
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
        if settings.RATE_LIMIT_ENABLED:
            global_rate_limiter.record_hit("login_failed_ip", ip_key)
            global_rate_limiter.record_hit("login_failed_phone", phone_key)
            global_rate_limiter.record_failed_login(payload.phone)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid phone number or OTP",
        )

    # Clear lockout counters upon successful login
    if settings.RATE_LIMIT_ENABLED:
        global_rate_limiter.record_hit("login_success_ip", ip_key)
        global_rate_limiter.record_hit("login_success_phone", phone_key)
        global_rate_limiter.record_successful_login(payload.phone)

    token, expires_at = generate_citizen_token_with_expiry(citizen.id)
    return LoginResponse(
        token=token,
        citizen_id=citizen.id,
        token_type="bearer",
        name=citizen.full_name,
        phone=citizen.phone,
        preferred_lang=citizen.preferred_lang,
        expires_at=expires_at,
    )


@router.post(
    "/otp/request",
    response_model=OTPRequestResponse,
    summary="Request a one-time password (OTP) for citizen authentication",
    tags=["auth"],
    dependencies=[
        Depends(rate_limit("otp_request_ip", 30, 60, "ip")),
        Depends(rate_limit("otp_request_phone", 5, 600, "phone")),
    ],
    responses=make_error_responses(400, 422, 429, 501),
)
async def request_otp(
    payload: OTPRequest,
) -> OTPRequestResponse:
    """Request an OTP for the given phone number.

    Always returns 200 {"status": "sent"} regardless of whether the phone is registered
    to prevent citizen account enumeration.
    """
    otp_provider = get_otp_provider()
    try:
        otp_provider.send_otp(payload.phone)
    except NotImplementedError as exc:
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Real SMS OTP provider is not implemented",
        ) from exc

    return OTPRequestResponse(status="sent")


@router.post(
    "/otp/verify",
    response_model=LoginResponse,
    summary="Verify OTP and authenticate citizen",
    tags=["auth"],
    responses=make_error_responses(400, 401, 422, 429, 501),
)
async def verify_otp(
    payload: OTPVerifyRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Verify citizen phone OTP and issue cryptographically signed session token."""
    return await perform_citizen_login(payload, request, db)


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Authenticate citizen using phone and OTP (alias of /otp/verify)",
    tags=["auth"],
    responses=make_error_responses(400, 401, 422, 429, 501),
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Authenticate citizen using phone and OTP (alias of /otp/verify for backwards compatibility)."""
    return await perform_citizen_login(payload, request, db)
