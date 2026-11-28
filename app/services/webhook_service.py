from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import time
from typing import Any
import urllib.parse

import httpx

from app.core.config import get_settings
import app.db.session as db_session
from app.models.entities import CallSession

logger = logging.getLogger(__name__)


def _validate_parsed_url_and_ip(parsed: urllib.parse.ParseResult, demo_mode: bool, addr_infos: list[Any]) -> bool:
    if demo_mode:
        return parsed.scheme in ("http", "https")

    if parsed.scheme.lower() != "https":
        logger.warning("Webhook URL rejected: HTTPS is required in production (got %s)", parsed.scheme)
        return False

    for info in addr_infos:
        ip_str = info[4][0]
        try:
            ip = ipaddress.ip_address(ip_str)
            if (
                ip.is_loopback
                or ip.is_private
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
            ):
                logger.warning("Webhook URL rejected: %s resolves to restricted IP %s", parsed.hostname, ip_str)
                return False
        except ValueError:
            return False
    return True


def is_safe_webhook_url(url: str, demo_mode: bool) -> bool:
    """Validate webhook URL against SSRF attacks (sync)."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False

    if not parsed.scheme or not parsed.hostname:
        return False

    if demo_mode:
        return parsed.scheme in ("http", "https")

    if parsed.scheme.lower() != "https":
        return False

    try:
        addr_infos = socket.getaddrinfo(parsed.hostname, None)
    except Exception as exc:
        logger.warning("Webhook URL hostname resolution failed for %s: %s", parsed.hostname, exc)
        return False

    return _validate_parsed_url_and_ip(parsed, demo_mode, addr_infos)


async def is_safe_webhook_url_async(url: str, demo_mode: bool) -> bool:
    """Validate webhook URL against SSRF attacks (async, running getaddrinfo in thread)."""
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False

    if not parsed.scheme or not parsed.hostname:
        return False

    if demo_mode:
        return parsed.scheme in ("http", "https")

    if parsed.scheme.lower() != "https":
        return False

    try:
        addr_infos = await asyncio.to_thread(socket.getaddrinfo, parsed.hostname, None)
    except Exception as exc:
        logger.warning("Webhook URL hostname resolution failed for %s: %s", parsed.hostname, exc)
        return False

    return _validate_parsed_url_and_ip(parsed, demo_mode, addr_infos)


async def deliver_webhook(session_id: str) -> bool:
    """Deliver signed post-call summary webhook with exponential backoff and SSRF protection."""
    settings = get_settings()
    url = settings.WEBHOOK_URL.strip() if settings.WEBHOOK_URL else ""
    secret = settings.WEBHOOK_SECRET

    if not url:
        return False

    async with db_session.async_session_maker() as db:
        call_session = await db.get(CallSession, session_id)
        if not call_session:
            return False

        # Validate URL safety
        if not await is_safe_webhook_url_async(url, settings.DEMO_MODE):
            logger.warning("Webhook delivery aborted: URL %s failed safety checks", url)
            call_session.webhook_status = "FAILED"
            await db.commit()
            return False

        ended_iso = (
            call_session.ended_at.isoformat()
            if call_session.ended_at
            else datetime.now(timezone.utc).isoformat()
        )
        payload: dict[str, Any] = {
            "event": "call.completed",
            "call_id": call_session.id,
            "citizen_id": call_session.citizen_id,
            "ended_at": ended_iso,
            "summary": call_session.summary or {},
        }

        raw_body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        timestamp = str(int(time.time()))

        # X-GovAI-Signature = "sha256=" + HMAC-SHA256(secret, timestamp + "." + raw_body)
        to_sign = f"{timestamp}.".encode("utf-8") + raw_body
        signature = hmac.new(secret.encode("utf-8"), to_sign, hashlib.sha256).hexdigest()

        headers = {
            "Content-Type": "application/json",
            "X-GovAI-Timestamp": timestamp,
            "X-GovAI-Signature": f"sha256={signature}",
        }

        # 3 attempts with 1s, 2s, 4s backoff
        backoffs = [1, 2, 4]
        delivered = False

        for attempt, delay in enumerate(backoffs, 1):
            try:
                async with httpx.AsyncClient(timeout=5.0) as client:
                    resp = await client.post(url, content=raw_body, headers=headers)
                    if resp.is_success:
                        delivered = True
                        break
                    else:
                        logger.warning(
                            "Webhook attempt %d returned status %d from endpoint",
                            attempt,
                            resp.status_code,
                        )
            except Exception as exc:
                logger.warning("Webhook attempt %d error: %s", attempt, exc)

            if attempt < len(backoffs):
                await asyncio.sleep(delay)

        call_session.webhook_status = "DELIVERED" if delivered else "FAILED"
        await db.commit()
        return delivered
