import base64
from datetime import datetime, timezone
import hashlib
import hmac
import time
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.models.entities import Citizen


def generate_citizen_token_with_expiry(citizen_id: int) -> tuple[str, str]:
    """Generate HMAC-signed bearer token for citizen along with ISO 8601 UTC expiry timestamp."""
    settings = get_settings()
    ts = int(time.time())
    payload = f"{citizen_id}:{ts}"
    sig = hmac.new(
        settings.CITIZEN_TOKEN_SECRET.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    raw = f"{payload}:{sig}"
    token = base64.urlsafe_b64encode(raw.encode()).decode()
    expires_at = datetime.fromtimestamp(ts + settings.TOKEN_TTL_SECONDS, tz=timezone.utc).isoformat()
    return token, expires_at


def generate_citizen_token(citizen_id: int) -> str:
    token, _ = generate_citizen_token_with_expiry(citizen_id)
    return token


def verify_citizen_token(token: str) -> Optional[int]:
    settings = get_settings()
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        parts = raw.split(":")
        if len(parts) != 3:
            return None
        citizen_id_str, ts_str, sig = parts
        if citizen_id_str == "officer":
            return None
        payload = f"{citizen_id_str}:{ts_str}"
        expected_sig = hmac.new(
            settings.CITIZEN_TOKEN_SECRET.encode(),
            payload.encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(sig, expected_sig):
            return None

        # Check token expiration timestamp
        ts = int(ts_str)
        now = int(time.time())
        if now - ts > settings.TOKEN_TTL_SECONDS:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Citizen token expired",
            )

        return int(citizen_id_str)
    except HTTPException:
        raise
    except Exception:
        return None


def generate_officer_token(name: str) -> tuple[str, str]:
    """Generate HMAC-signed bearer token for authenticated officers with role claim."""
    settings = get_settings()
    ts = int(time.time())
    payload = f"officer:{name}:{ts}"
    sig = hmac.new(
        settings.CITIZEN_TOKEN_SECRET.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    raw = f"{payload}:{sig}"
    token = base64.urlsafe_b64encode(raw.encode()).decode()
    expires_at = datetime.fromtimestamp(ts + settings.OFFICER_TOKEN_TTL_SECONDS, tz=timezone.utc).isoformat()
    return token, expires_at


def verify_officer_token(token: str) -> Optional[str]:
    """Verify an officer token, enforcing role claim, HMAC signature, and TTL."""
    settings = get_settings()
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        parts = raw.split(":")
        if len(parts) != 4:
            return None
        role, name, ts_str, sig = parts
        if role != "officer":
            return None
        payload = f"officer:{name}:{ts_str}"
        expected_sig = hmac.new(
            settings.CITIZEN_TOKEN_SECRET.encode(),
            payload.encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(sig, expected_sig):
            return None

        # Check token expiration timestamp
        ts = int(ts_str)
        now = int(time.time())
        if now - ts > settings.OFFICER_TOKEN_TTL_SECONDS:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Officer token expired",
            )

        return name
    except HTTPException:
        raise
    except Exception:
        return None


async def get_current_citizen(
    x_citizen_token: Optional[str] = Header(None, alias="X-Citizen-Token"),
    db: AsyncSession = Depends(get_db),
) -> Citizen:
    if not x_citizen_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required X-Citizen-Token header",
        )

    citizen_id = verify_citizen_token(x_citizen_token)
    if citizen_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-Citizen-Token",
        )

    res = await db.execute(select(Citizen).where(Citizen.id == citizen_id))
    citizen = res.scalar_one_or_none()
    if citizen is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Citizen associated with token no longer exists",
        )

    return citizen


async def require_officer_key(
    x_officer_key: Optional[str] = Header(None, alias="X-Officer-Key"),
    x_officer_token: Optional[str] = Header(None, alias="X-Officer-Token"),
) -> str:
    """Validate officer authentication via either X-Officer-Token or static X-Officer-Key."""
    settings = get_settings()

    # 1. Check token first if present
    if x_officer_token is not None:
        officer_name = verify_officer_token(x_officer_token)
        if officer_name:
            return officer_name
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired X-Officer-Token",
        )

    # 2. Check static key if present
    if x_officer_key is not None:
        if hmac.compare_digest(x_officer_key, settings.OFFICER_API_KEY):
            return "officer-key"
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Invalid officer API key",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing required authentication: provide X-Officer-Token or X-Officer-Key",
    )
