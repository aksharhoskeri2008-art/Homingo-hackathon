from __future__ import annotations

import re

# 12-digit Aadhaar number with optional spaces or hyphens
# Uses lookbehind and lookahead to ensure exactly 12 digits (avoiding 11 or 13+ digit numbers, or +91 prefixes)
AADHAAR_REGEX = re.compile(r"(?<![\d+])(\d{4})([-\s]?)(\d{4})([-\s]?)(\d{4})(?!\d)")

# 10-digit Indian mobile number starting with 6-9, optional +91 or 0 prefix
# Uses lookbehind and lookahead so 11-digit or longer numbers are not matched
PHONE_REGEX = re.compile(
    r"(?<!\d)(?P<prefix>(?:\+91[\s-]?)?|0)?(?P<first6>[6-9]\d{5})(?P<last4>\d{4})(?!\d)"
)

# Indian PAN number: 5 letters, 4 digits, 1 letter (case-insensitive)
PAN_REGEX = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")

# Email address regex
EMAIL_REGEX = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def _mask_aadhaar(match: re.Match) -> str:
    sep1 = match.group(2)
    sep2 = match.group(4)
    last4 = match.group(5)
    return f"XXXX{sep1}XXXX{sep2}{last4}"


def _mask_phone(match: re.Match) -> str:
    prefix = match.group("prefix") or ""
    last4 = match.group("last4")
    return f"{prefix}XXXXXX{last4}"


def mask_pii(text: str) -> str:
    """Mask PII in input text.

    - 12-digit Aadhaar: keeps last 4 digits (e.g. 'XXXX XXXX 9012', 'XXXX-XXXX-9012', 'XXXXXXXX9012')
    - 10-digit Indian Mobile (with or without +91/0): keeps last 4 digits (e.g. 'XXXXXX3210', '+91 XXXXXX3210')
    - PAN numbers: masked as '[REDACTED_PAN]'
    - Email addresses: masked as '[REDACTED_EMAIL]'

    Preserves 11-digit numbers, years (e.g. 2026), amounts (e.g. 1,50,000), pincodes (560001).
    """
    if not text:
        return text

    # 1. Mask Email
    s = EMAIL_REGEX.sub("[REDACTED_EMAIL]", text)

    # 2. Mask PAN
    s = PAN_REGEX.sub("[REDACTED_PAN]", s)

    # 3. Mask Phone (10 digits starting with 6-9)
    s = PHONE_REGEX.sub(_mask_phone, s)

    # 4. Mask Aadhaar (12 digits)
    s = AADHAAR_REGEX.sub(_mask_aadhaar, s)

    return s
