import logging
import re

from app.core.config import get_settings
from app.core.pii import mask_pii

# Patterns to mask in logs
TOKEN_REGEX = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._~+/-]+=*|token['\":\s=]+[A-Za-z0-9._~+/-]+=*|key['\":\s=]+[A-Za-z0-9._~+/-]+=*)"
)


class RedactingFormatter(logging.Formatter):
    """Custom logging formatter that scrubs PII and secret API keys."""

    def format(self, record: logging.LogRecord) -> str:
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
        handler.setFormatter(
            RedactingFormatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )
        logger.addHandler(handler)
