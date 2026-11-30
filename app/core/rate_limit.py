"""In-memory thread-safe sliding window rate limiter and login brute-force guard."""

from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import logging
import threading
import time
from typing import Any, Callable, Optional

from fastapi import HTTPException, Request, Response, status

from app.core.config import get_settings
from app.core.security import verify_citizen_token

logger = logging.getLogger(__name__)


def get_client_ip(request: Request, trust_proxy: bool = False) -> str:
    """Extract client IP address, honoring X-Forwarded-For only when trust_proxy is True."""
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


class RateLimiter:
    """Thread-safe, in-memory sliding-window rate limiter with bounded storage."""

    def __init__(self, time_func: Optional[Callable[[], float]] = None) -> None:
        self._lock = threading.Lock()
        self._time_func: Callable[[], float] = time_func or time.time
        # Key format: (limiter_name, bucket_key) -> list of timestamp floats
        self._buckets: dict[tuple[str, str], list[float]] = defaultdict(list)
        # Phone lockout tracking: phone -> list of failed attempt timestamps
        self._failed_logins: dict[str, list[float]] = defaultdict(list)
        # Phone lockout expiry: phone -> locked_until timestamp
        self._phone_lockouts: dict[str, float] = {}
        # Officer IP lockout tracking: ip -> list of failed attempt timestamps (10m window)
        self._failed_officer_logins_ip: dict[str, list[float]] = defaultdict(list)
        # Officer IP lockout expiry: ip -> locked_until timestamp (5m lock)
        self._officer_ip_lockouts: dict[str, float] = {}
        # Officer global failed attempts: list of timestamps (10m window)
        self._failed_officer_logins_global: list[float] = []
        # Officer global cool-down expiry: locked_until timestamp (2m cooldown)
        self._officer_global_cooldown_until: float = 0.0
        self._last_cleanup: float = self._time_func()
        self._max_keys: int = 50000

    def get_time(self) -> float:
        return self._time_func()

    def set_time_func(self, fn: Optional[Callable[[], float]]) -> None:
        with self._lock:
            self._time_func = fn or time.time

    def reset(self) -> None:
        """Clear all tracked limits and lockouts (primarily for testing)."""
        with self._lock:
            self._buckets.clear()
            self._failed_logins.clear()
            self._phone_lockouts.clear()
            self._failed_officer_logins_ip.clear()
            self._officer_ip_lockouts.clear()
            self._failed_officer_logins_global.clear()
            self._officer_global_cooldown_until = 0.0
            self._last_cleanup = self._time_func()

    def _cleanup_stale_keys_locked(self, now: float) -> None:
        """Periodic maintenance removing expired timestamps and empty buckets."""
        if now - self._last_cleanup < 60.0 and len(self._buckets) < self._max_keys:
            return

        self._last_cleanup = now
        stale_keys = []
        for key, timestamps in self._buckets.items():
            valid = [t for t in timestamps if now - t < 3600.0]
            if not valid:
                stale_keys.append(key)
            else:
                self._buckets[key] = valid
        for k in stale_keys:
            self._buckets.pop(k, None)

        # Cleanup expired phone lockouts and old failed logins
        expired_phones = [p for p, until in self._phone_lockouts.items() if now >= until]
        for p in expired_phones:
            self._phone_lockouts.pop(p, None)

        stale_failed = []
        for p, attempts in self._failed_logins.items():
            valid_attempts = [t for t in attempts if now - t < 600.0]
            if not valid_attempts:
                stale_failed.append(p)
            else:
                self._failed_logins[p] = valid_attempts
        for p in stale_failed:
            self._failed_logins.pop(p, None)

        # Cleanup expired officer IP lockouts and old failed attempts
        expired_officer_ips = [ip for ip, until in self._officer_ip_lockouts.items() if now >= until]
        for ip in expired_officer_ips:
            self._officer_ip_lockouts.pop(ip, None)

        stale_officer_ips = []
        for ip, attempts in self._failed_officer_logins_ip.items():
            valid_attempts = [t for t in attempts if now - t < 600.0]
            if not valid_attempts:
                stale_officer_ips.append(ip)
            else:
                self._failed_officer_logins_ip[ip] = valid_attempts
        for ip in stale_officer_ips:
            self._failed_officer_logins_ip.pop(ip, None)

        self._failed_officer_logins_global = [t for t in self._failed_officer_logins_global if now - t < 600.0]
        if now >= self._officer_global_cooldown_until:
            self._officer_global_cooldown_until = 0.0

    def check_and_record(
        self,
        name: str,
        key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> tuple[bool, int, int]:
        """Check sliding window limit.

        Returns:
            (allowed: bool, remaining: int, retry_after: int)
        """
        now = self.get_time()
        with self._lock:
            self._cleanup_stale_keys_locked(now)

            bucket_key = (name, key)
            timestamps = self._buckets[bucket_key]
            valid = [t for t in timestamps if now - t < window_seconds]

            if len(valid) >= limit:
                oldest = min(valid)
                retry_after = max(1, int(window_seconds - (now - oldest) + 0.999))
                self._buckets[bucket_key] = valid
                return False, 0, retry_after

            valid.append(now)
            self._buckets[bucket_key] = valid
            remaining = max(0, limit - len(valid))
            return True, remaining, 0

    def check_limit(
        self,
        name: str,
        key: str,
        limit: int,
        window_seconds: int = 60,
    ) -> tuple[bool, int, int]:
        """Check sliding window limit without recording a timestamp.

        Returns:
            (allowed: bool, remaining: int, retry_after: int)
        """
        now = self.get_time()
        with self._lock:
            self._cleanup_stale_keys_locked(now)

            bucket_key = (name, key)
            timestamps = self._buckets[bucket_key]
            valid = [t for t in timestamps if now - t < window_seconds]

            if len(valid) >= limit:
                oldest = min(valid)
                retry_after = max(1, int(window_seconds - (now - oldest) + 0.999))
                self._buckets[bucket_key] = valid
                return False, 0, retry_after

            remaining = max(0, limit - len(valid))
            return True, remaining, 0

    def record_hit(self, name: str, key: str) -> None:
        """Record an event timestamp into the sliding window bucket."""
        now = self.get_time()
        with self._lock:
            bucket_key = (name, key)
            self._buckets[bucket_key].append(now)

    def check_phone_lockout(self, phone: str) -> Optional[int]:
        """Check if phone number is locked due to repeated failed logins.

        Returns remaining lock seconds if locked, else None.
        """
        now = self.get_time()
        with self._lock:
            locked_until = self._phone_lockouts.get(phone, 0.0)
            if now < locked_until:
                return max(1, int(locked_until - now + 0.999))
            if phone in self._phone_lockouts:
                self._phone_lockouts.pop(phone, None)
            return None

    def record_failed_login(self, phone: str) -> Optional[int]:
        """Record a failed login attempt for phone.

        After 5 failed attempts within 10 minutes (600s), locks phone for 5 minutes (300s).
        Returns remaining lock seconds if now locked, else None.
        """
        now = self.get_time()
        with self._lock:
            attempts = [t for t in self._failed_logins[phone] if now - t < 600.0]
            attempts.append(now)
            self._failed_logins[phone] = attempts

            if len(attempts) >= 5:
                lock_duration = 300.0  # 5 minutes
                self._phone_lockouts[phone] = now + lock_duration
                self._failed_logins[phone] = []
                return int(lock_duration)
            return None

    def record_successful_login(self, phone: str) -> None:
        """Clear failed attempts and lockouts upon successful authentication."""
        with self._lock:
            self._failed_logins.pop(phone, None)
            self._phone_lockouts.pop(phone, None)
            self._buckets.pop(("login_failed_phone", f"phone:{phone}"), None)

    def check_officer_global_cooldown(self) -> Optional[int]:
        """Check if officer login is globally in cooldown (20 failures in 10m locks for 2m).

        Returns remaining seconds if active, else None.
        """
        now = self.get_time()
        with self._lock:
            if now < self._officer_global_cooldown_until:
                return max(1, int(self._officer_global_cooldown_until - now + 0.999))
            self._officer_global_cooldown_until = 0.0
            return None

    def check_officer_ip_lockout(self, client_ip: str) -> Optional[int]:
        """Check if client IP is locked for officer login (5 failures in 10m locks for 5m).

        Returns remaining seconds if active, else None.
        """
        now = self.get_time()
        with self._lock:
            locked_until = self._officer_ip_lockouts.get(client_ip, 0.0)
            if now < locked_until:
                return max(1, int(locked_until - now + 0.999))
            self._officer_ip_lockouts.pop(client_ip, None)
            return None

    def record_failed_officer_login(self, client_ip: str) -> tuple[Optional[int], Optional[int]]:
        """Record a failed officer login attempt for client_ip.

        Returns (ip_lock_seconds, global_cooldown_seconds).
        - 5 failures per IP in 10 minutes lock that IP for 5 minutes (300s).
        - 20 failures globally in 10 minutes put officer login in 2-minute (120s) cool-down.
        """
        now = self.get_time()
        with self._lock:
            # 1. Update IP tracking (10m window)
            ip_attempts = [t for t in self._failed_officer_logins_ip[client_ip] if now - t < 600.0]
            ip_attempts.append(now)
            self._failed_officer_logins_ip[client_ip] = ip_attempts

            ip_lock_seconds: Optional[int] = None
            if len(ip_attempts) >= 5:
                ip_lock_seconds = 300  # 5 minutes
                self._officer_ip_lockouts[client_ip] = now + float(ip_lock_seconds)
                self._failed_officer_logins_ip[client_ip] = []

            # 2. Update global tracking (10m window)
            global_attempts = [t for t in self._failed_officer_logins_global if now - t < 600.0]
            global_attempts.append(now)
            self._failed_officer_logins_global = global_attempts

            global_cooldown_seconds: Optional[int] = None
            if len(global_attempts) >= 20:
                global_cooldown_seconds = 120  # 2 minutes
                self._officer_global_cooldown_until = now + float(global_cooldown_seconds)
                self._failed_officer_logins_global = []

            return ip_lock_seconds, global_cooldown_seconds

    def record_successful_officer_login(self, client_ip: str) -> None:
        """Clear failed attempts and lockout for this client IP only upon successful login.

        Global failed counter is not reset.
        """
        with self._lock:
            self._failed_officer_logins_ip.pop(client_ip, None)
            self._officer_ip_lockouts.pop(client_ip, None)


# Global singleton rate limiter
global_rate_limiter = RateLimiter()


def reset_rate_limiter() -> None:
    """Convenience helper to reset global rate limiter."""
    global_rate_limiter.reset()


async def resolve_rate_limit_key(request: Request, key_type: str) -> str:
    """Resolve identifier key string based on key_type."""
    settings = get_settings()
    client_ip = get_client_ip(request, trust_proxy=settings.TRUST_PROXY)

    if key_type == "ip":
        return f"ip:{client_ip}"

    if key_type == "officer":
        key = request.headers.get("x-officer-key")
        if key:
            key_hash = hashlib.sha256(key.strip().encode()).hexdigest()[:16]
            return f"officer:{key_hash}"
        return f"ip:{client_ip}"

    if key_type == "citizen":
        token = request.headers.get("x-citizen-token")
        if token:
            try:
                citizen_id = verify_citizen_token(token)
                if citizen_id is not None:
                    return f"citizen:{citizen_id}"
            except Exception:
                pass
            return f"token:{token[:24]}"
        return f"ip:{client_ip}"

    if key_type == "phone":
        if request.method in ("POST", "PUT", "PATCH"):
            try:
                body_bytes = await request.body()
                if body_bytes:
                    data = json.loads(body_bytes.decode("utf-8"))
                    phone = data.get("phone")
                    if phone:
                        return f"phone:{str(phone).strip()}"
            except Exception:
                pass
        return f"ip:{client_ip}"

    return f"generic:{client_ip}"


def rate_limit(
    name: str,
    limit: int,
    window_seconds: int = 60,
    key: str = "citizen",
) -> Callable[..., Any]:
    """Dependency factory enforcing rate limits on endpoints.

    Attaches X-RateLimit-Remaining header on success.
    Raises HTTPException 429 with Retry-After header on limit breach.
    """

    async def _rate_limiter_dependency(request: Request, response: Response) -> None:
        settings = get_settings()
        if not settings.RATE_LIMIT_ENABLED:
            return

        bucket_key = await resolve_rate_limit_key(request, key)
        allowed, remaining, retry_after = global_rate_limiter.check_and_record(
            name=name,
            key=bucket_key,
            limit=limit,
            window_seconds=window_seconds,
        )

        if not allowed:
            logger.warning(
                "Rate limit exceeded: limiter='%s', key='%s', limit=%d/%ds, retry_after=%ds",
                name,
                bucket_key,
                limit,
                window_seconds,
                retry_after,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded for {name}. Please retry after {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

        response.headers["X-RateLimit-Remaining"] = str(remaining)

    return _rate_limiter_dependency
