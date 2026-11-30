"""Site Access Code protection gate for demo deployments.

When SITE_ACCESS_CODE is set in the environment, protects all HTML pages and API routes
(except /api/v1/health/live and static assets) behind a short signed HttpOnly cookie.
"""

from __future__ import annotations

from collections import defaultdict
import hashlib
import hmac
import logging
import threading
import time
from typing import Callable, Optional

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.core.config import Settings, get_settings
from app.core.rate_limit import get_client_ip

logger = logging.getLogger(__name__)

COOKIE_NAME = "site_access"
COOKIE_MAX_AGE = 12 * 3600  # 12 hours in seconds

router = APIRouter(include_in_schema=False)


def is_exempt_from_site_access(path: str) -> bool:
    """Return True if path never requires the site access code."""
    if path == "/access" or path.startswith("/access/"):
        return True
    if path == "/api/v1/health/live":
        return True
    if path.startswith("/assets/"):
        return True
    if path in ("/favicon.ico", "/robots.txt"):
        return True
    return False


class SiteAccessLimiter:
    """Thread-safe lockout tracking for failed site access code attempts.

    5 wrong attempts per IP per 10 minutes (600s) lock the IP for 10 minutes (600s).
    """

    def __init__(self, time_func: Optional[Callable[[], float]] = None) -> None:
        self._lock = threading.Lock()
        self._time_func = time_func or time.time
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lockouts: dict[str, float] = {}

    def get_time(self) -> float:
        return self._time_func()

    def set_time_func(self, fn: Optional[Callable[[], float]]) -> None:
        with self._lock:
            self._time_func = fn or time.time

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._lockouts.clear()

    def check_lockout(self, client_ip: str) -> Optional[int]:
        now = self.get_time()
        with self._lock:
            locked_until = self._lockouts.get(client_ip, 0.0)
            if now < locked_until:
                return max(1, int(locked_until - now + 0.999))
            if client_ip in self._lockouts:
                self._lockouts.pop(client_ip, None)
            return None

    def record_failure(self, client_ip: str) -> Optional[int]:
        now = self.get_time()
        with self._lock:
            valid = [t for t in self._failures[client_ip] if now - t < 600.0]
            valid.append(now)
            self._failures[client_ip] = valid

            if len(valid) >= 5:
                lock_duration = 600.0  # 10 minutes
                self._lockouts[client_ip] = now + lock_duration
                self._failures[client_ip] = []
                return int(lock_duration)
            return None

    def record_success(self, client_ip: str) -> None:
        with self._lock:
            self._failures.pop(client_ip, None)
            self._lockouts.pop(client_ip, None)


site_access_limiter = SiteAccessLimiter()


def create_site_access_token(settings: Optional[Settings] = None, max_age: int = COOKIE_MAX_AGE) -> str:
    """Generate a signed access token valid for max_age seconds."""
    cfg = settings or get_settings()
    now = site_access_limiter.get_time()
    expires_at = int(now + max_age)
    secret = cfg.CITIZEN_TOKEN_SECRET or "site-access-secret-fallback"

    payload = f"{int(now)}:{expires_at}"
    signature = hmac.new(
        secret.encode("utf-8"),
        f"site_access:{payload}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:32]

    return f"{payload}:{signature}"


def verify_site_access_token(token: Optional[str], settings: Optional[Settings] = None) -> bool:
    """Verify that a signed access token has a valid signature and has not expired."""
    if not token or not isinstance(token, str):
        return False

    parts = token.split(":")
    if len(parts) != 3:
        return False

    issued_str, expires_str, sig = parts
    try:
        now = site_access_limiter.get_time()
        expires_at = int(expires_str)
        if now > expires_at:
            return False

        cfg = settings or get_settings()
        secret = cfg.CITIZEN_TOKEN_SECRET or "site-access-secret-fallback"
        payload = f"{issued_str}:{expires_str}"
        expected_sig = hmac.new(
            secret.encode("utf-8"),
            f"site_access:{payload}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:32]

        return hmac.compare_digest(sig, expected_sig)
    except Exception:
        return False


def is_valid_site_access_cookie(cookie_val: Optional[str], settings: Optional[Settings] = None) -> bool:
    """Helper to check cookie validity against configured settings."""
    cfg = settings or get_settings()
    if not cfg.SITE_ACCESS_CODE or not cfg.SITE_ACCESS_CODE.strip():
        return True
    return verify_site_access_token(cookie_val, cfg)


def render_access_page(
    error_msg: str = "",
    next_url: str = "/",
    status_code: int = 200,
    headers: Optional[dict[str, str]] = None,
) -> HTMLResponse:
    """Render the minimal, self-contained /access challenge page."""
    safe_next = next_url if (next_url and next_url.startswith("/") and not next_url.startswith("//")) else "/"
    error_html = f'<div class="access-alert">{error_msg}</div>' if error_msg else ""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Protected Access - GovAI Platform</title>
  <link rel="stylesheet" href="/assets/css/variables.css">
  <link rel="stylesheet" href="/assets/css/base.css">
  <link rel="stylesheet" href="/assets/css/components.css">
  <style>
    body {{
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      background: #f8fafc;
      margin: 0;
      padding: 1.5rem;
      font-family: system-ui, -apple-system, sans-serif;
    }}
    .access-card {{
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 0.75rem;
      box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
      width: 100%;
      max-width: 420px;
      padding: 2rem;
      box-sizing: border-box;
    }}
    .access-badge {{
      display: inline-block;
      background: #e0f2fe;
      color: #0369a1;
      font-size: 0.8rem;
      font-weight: 600;
      padding: 0.25rem 0.6rem;
      border-radius: 9999px;
      margin-bottom: 0.75rem;
    }}
    .access-title {{
      font-size: 1.35rem;
      font-weight: 700;
      color: #0f172a;
      margin: 0 0 0.5rem 0;
    }}
    .access-desc {{
      color: #64748b;
      font-size: 0.9rem;
      line-height: 1.4;
      margin: 0 0 1.5rem 0;
    }}
    .access-alert {{
      background: #fee2e2;
      color: #991b1b;
      border: 1px solid #fecaca;
      padding: 0.75rem 1rem;
      border-radius: 0.5rem;
      font-size: 0.875rem;
      margin-bottom: 1.25rem;
    }}
    .form-group {{
      margin-bottom: 1.25rem;
    }}
    .form-group label {{
      display: block;
      font-size: 0.875rem;
      font-weight: 600;
      color: #334155;
      margin-bottom: 0.35rem;
    }}
    .form-control {{
      width: 100%;
      padding: 0.65rem 0.85rem;
      border: 1px solid #cbd5e1;
      border-radius: 0.375rem;
      font-size: 0.95rem;
      box-sizing: border-box;
    }}
    .form-control:focus {{
      outline: none;
      border-color: #2563eb;
      box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15);
    }}
    .btn-submit {{
      width: 100%;
      padding: 0.75rem;
      background: #1e3a8a;
      color: white;
      font-weight: 600;
      font-size: 0.95rem;
      border: none;
      border-radius: 0.375rem;
      cursor: pointer;
    }}
    .btn-submit:hover {{
      background: #1e40af;
    }}
  </style>
</head>
<body>
  <div class="access-card">
    <span class="access-badge">🔒 Restricted Demonstration</span>
    <h1 class="access-title">Site Access Required</h1>
    <p class="access-desc">Enter the demonstration site access code to access Janaseva AI services and portals.</p>
    {error_html}
    <form method="POST" action="/access">
      <input type="hidden" name="next" value="{safe_next}">
      <div class="form-group">
        <label for="access_code">Site Access Code</label>
        <input type="password" id="access_code" name="access_code" class="form-control" placeholder="Enter access code" required autofocus autocomplete="off">
      </div>
      <button type="submit" class="btn-submit">Enter Platform</button>
    </form>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html, status_code=status_code, headers=headers)


@router.get("/access")
async def get_access_page(request: Request, next: str = "/") -> Response:
    settings = get_settings()
    if not settings.SITE_ACCESS_CODE or not settings.SITE_ACCESS_CODE.strip():
        raise HTTPException(status_code=404, detail="Not Found")

    client_ip = get_client_ip(request, trust_proxy=settings.TRUST_PROXY)
    retry_after = site_access_limiter.check_lockout(client_ip)
    if retry_after is not None:
        return render_access_page(
            error_msg=f"Too many failed attempts. Try again in {retry_after}s.",
            next_url=next,
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    cookie_val = request.cookies.get(COOKIE_NAME)
    if is_valid_site_access_cookie(cookie_val, settings):
        safe_next = next if (next and next.startswith("/") and not next.startswith("//")) else "/"
        return RedirectResponse(url=safe_next, status_code=303)

    return render_access_page(next_url=next, status_code=200)


@router.post("/access")
async def post_access(request: Request) -> Response:
    settings = get_settings()
    if not settings.SITE_ACCESS_CODE or not settings.SITE_ACCESS_CODE.strip():
        raise HTTPException(status_code=404, detail="Not Found")

    client_ip = get_client_ip(request, trust_proxy=settings.TRUST_PROXY)
    retry_after = site_access_limiter.check_lockout(client_ip)
    content_type = request.headers.get("content-type", "").lower()
    is_json = "application/json" in content_type

    if retry_after is not None:
        if is_json:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many failed attempts. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )
        return render_access_page(
            error_msg=f"Too many failed attempts. Try again in {retry_after}s.",
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    access_code = ""
    next_url = "/"
    if is_json:
        try:
            body = await request.json()
            if isinstance(body, dict):
                access_code = str(body.get("access_code") or "")
                next_url = str(body.get("next") or "/")
        except Exception:
            pass
    else:
        try:
            form = await request.form()
            access_code = str(form.get("access_code") or "")
            next_url = str(form.get("next") or "/")
        except Exception:
            pass

    safe_next = next_url if (next_url and next_url.startswith("/") and not next_url.startswith("//")) else "/"

    valid = bool(
        access_code
        and hmac.compare_digest(access_code.strip(), settings.SITE_ACCESS_CODE.strip())
    )

    if not valid:
        locked_duration = site_access_limiter.record_failure(client_ip)
        if locked_duration is not None:
            if is_json:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many failed attempts. Please try again later."},
                    headers={"Retry-After": str(locked_duration)},
                )
            return render_access_page(
                error_msg=f"Too many failed attempts. Locked for {locked_duration}s.",
                next_url=safe_next,
                status_code=429,
                headers={"Retry-After": str(locked_duration)},
            )

        if is_json:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid access code"},
            )
        return render_access_page(
            error_msg="Invalid access code",
            next_url=safe_next,
            status_code=401,
        )

    site_access_limiter.record_success(client_ip)
    token = create_site_access_token(settings)

    is_https = (request.url.scheme == "https")
    if settings.TRUST_PROXY:
        xfp = request.headers.get("x-forwarded-proto", "").lower()
        if "https" in xfp:
            is_https = True

    response: Response
    if is_json:
        response = JSONResponse(
            status_code=200,
            content={"status": "ok", "next": safe_next},
        )
    else:
        response = RedirectResponse(url=safe_next, status_code=303)

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
    )
    return response
