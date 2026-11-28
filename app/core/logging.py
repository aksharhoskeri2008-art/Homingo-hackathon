from contextvars import ContextVar
import logging
import re

from app.core.config import get_settings
from app.core.pii import mask_pii

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def get_request_id() -> str:
    return request_id_ctx.get()


def set_request_id(req_id: str) -> None:
    request_id_ctx.set(req_id)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get() or "-"
        return True

# Patterns to mask in logs
TOKEN_REGEX = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._~+/-]+=*|token['\":\s=]+[A-Za-z0-9._~+/-]+=*|key['\":\s=]+[A-Za-z0-9._~+/-]+=*)"
)


class RedactingFormatter(logging.Formatter):
    """Custom logging formatter that scrubs PII and secret API keys."""

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_ctx.get() or "-"
        orig = super().format(record)
        settings = get_settings()

        # Scrub configured secret keys
        secrets = [
            settings.GEMINI_API_KEY,
            settings.SARVAM_API_KEY,
            settings.OFFICER_API_KEY,
            settings.CITIZEN_TOKEN_SECRET,
            getattr(settings, "WEBHOOK_SECRET", ""),
        ]
        for secret in secrets:
            if secret and len(secret) > 4:
                orig = orig.replace(secret, "[REDACTED_SECRET]")

        # Mask PII (Aadhaar, Phone, PAN, Email)
        orig = mask_pii(orig)

        return orig


def setup_logging() -> None:
    logger = logging.getLogger("app")
    logger.setLevel(logging.INFO)

    # Avoid duplicate handlers
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(RequestIdFilter())
        handler.setFormatter(
            RedactingFormatter("%(asctime)s - [req:%(request_id)s] - %(name)s - %(levelname)s - %(message)s")
        )
        logger.addHandler(handler)
