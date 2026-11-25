import base64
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


def generate_citizen_token(citizen_id: int) -> str:
    settings = get_settings()
    ts = int(time.time())
    payload = f"{citizen_id}:{ts}"
    sig = hmac.new(
        settings.CITIZEN_TOKEN_SECRET.encode(),
        payload.encode(),
        hashlib.sha256,
    ).hexdigest()
    raw = f"{payload}:{sig}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def verify_citizen_token(token: str) -> Optional[int]:
    settings = get_settings()
    try:
        raw = base64.urlsafe_b64decode(token.encode()).decode()
        parts = raw.split(":")
        if len(parts) != 3:
            return None
        citizen_id_str, ts_str, sig = parts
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
) -> str:
    settings = get_settings()
    if not x_officer_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required X-Officer-Key header",
        )

    if not hmac.compare_digest(x_officer_key, settings.OFFICER_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Invalid officer API key",
        )

    return x_officer_key
