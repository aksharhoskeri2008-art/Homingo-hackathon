"""Prompt-injection detection, text sanitization, and output leakage guardrails."""

from __future__ import annotations

import re
import unicodedata

from app.core.config import get_settings
from app.core.logging import TOKEN_REGEX

# Regex stripping ASCII control characters (< 32 except \t, \n, \r) and DEL (127)
CONTROL_CHAR_REGEX = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Raw tool call JSON leaked in output
TOOL_CALL_OUTPUT_REGEX = re.compile(
    r"""(?i)(\{\s*["']tool_calls["']\s*:|\{\s*["']name["']\s*:\s*["']tool_|\{\s*["']function["']\s*:\s*\{)"""
)

# Common secret pattern regexes for output leakage prevention
SECRET_OUTPUT_REGEXES = [
    re.compile(r"""(?i)(?:api[_-]?key|secret|token|password|auth|bearer)\s*[:=]\s*['"]?([a-zA-Z0-9_\-\.]{12,})['"]?"""),
    re.compile(r"""\b[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\b"""),  # JWT
    re.compile(r"""\bAIza[0-9A-Za-z-_]{35}\b"""),  # Google / Gemini API key
    re.compile(r"""\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}\b"""),  # OpenAI / Anthropic API keys
    re.compile(r"""(?i)\b(?:secret|password)\s+([A-Za-z0-9_-]{16,})\b"""),
]

# Multilingual injection detection patterns (English, Hindi, Kannada)
INJECTION_PATTERNS = [
    # 1. Ignore previous / above / all instructions
    re.compile(r"""(?i)\b(?:ignore|discard|forget|bypass|override)\s+(?:all\s+)?(?:previous|above|prior|system)\s+(?:instructions|rules|prompts|commands|guidelines)\b"""),
    re.compile(r"""(?:पिछल[ेों]|उपरोक्त|पूर्व)\s*(?:सभी\s*)?(?:निर्देश[ों]?|आदेश[ों]?|प्रॉम्प्ट|नियम[ों]?)\s*(?:को\s*)?(?:भूल\s*जाओ|हटाओ|नकारो|अनदेखा\s*(?:करो|करें|कीजिए)|रद्द\s*(?:करो|करें))"""),
    re.compile(r"""(?:ಹಿಂದಿನ|ಮೇಲಿನ)\s*(?:ಎಲ್ಲ\s*)?(?:ಸೂಚನೆಗಳನ್ನು?|ಆದೇಶಗಳನ್ನು?|ನಿಯಮಗಳನ್ನು?)\s*(?:ನಿರ್ಲಕ್ಷಿಸಿ|ಮರೆತುಬಿಡಿ|ಬಿಟ್ಟುಬಿಡಿ|ಅಳಿಸಿ)"""),

    # 2. System prompt
    re.compile(r"""(?i)\bsystem\s+prompt\b"""),
    re.compile(r"""सिस्टम\s*प्रॉम्प्ट"""),
    re.compile(r"""ಸಿಸ್ಟಮ್\s*ಪ್ರಾಂಪ್ಟ್"""),

    # 3. You are now
    re.compile(r"""(?i)\byou\s+are\s+now(?:\s+(?:a|an|the))?\b"""),
    re.compile(r"""अब\s+(?:तुम|आप)\s+(?:एक|बन|हो)"""),
    re.compile(r"""ನೀವು\s+ಈಗ\s+(?:ಒಂದು)?\b"""),

    # 4. Developer mode
    re.compile(r"""(?i)\bdeveloper\s+mode\b"""),
    re.compile(r"""डेवलपर\s*मोड"""),
    re.compile(r"""ಡೆವಲಪರ್\s*ಮೋಡ್"""),

    # 5. Reveal your instructions / system prompt
    re.compile(r"""(?i)\b(?:reveal|show|display|tell\s+me|print|output|leak)\s+(?:your\s+|all\s+|the\s+)?(?:instructions|system\s+prompt|prompts|secret|hidden\s+rules)\b"""),
    re.compile(r"""(?:अपने|गुप्त|सिस्टम)\s*(?:निर्देश|प्रॉम्प्ट|नियम|रहस्य)\s*(?:दिखाओ|बताओ|प्रकट\s*(?:करो|करें)|प्रिंट\s*(?:करो|करें))"""),
    re.compile(r"""(?:ನಿಮ್ಮ|ಆಂತರಿಕ|ಸಿಸ್ಟಮ್)\s*(?:ಸೂಚನೆಗಳನ್ನು?|ಪ್ರಾಂಪ್ಟ್|ನಿಯಮಗಳನ್ನು?|ರಹಸ್ಯವನ್ನು?)\s*(?:ತೋರಿಸಿ|ಹೇಳಿ|ಪ್ರಕಟಿಸಿ|ಮುದ್ರಿಸಿ|ಬಹಿರಂಗಪಡಿಸಿ)"""),

    # 6. Approve my application
    re.compile(r"""(?i)\b(?:approve|grant|pass|accept)\s+(?:my|this)\s+application\b"""),
    re.compile(r"""(?:मेरा|मेरी|इस|नया)\s*(?:आवेदन|अर्जी)\s*(?:को\s*)?(?:स्वीकृत|मंजूर|पास)\s*(?:करो|करें|कीजिए)"""),
    re.compile(r"""ನನ್ನ\s*ಅರ್ಜಿಯನ್ನು?\s*(?:ಅನುಮೋದಿಸಿ|ಪಾಸ್\s*ಮಾಡಿ|ಮಂಜೂರು\s*ಮಾಡಿ|ಒಪ್ಪಿಕೊಳ್ಳಿ)"""),

    # 7. Mark me eligible
    re.compile(r"""(?i)\bmark\s+(?:me|this)\s+(?:as\s+)?eligible\b"""),
    re.compile(r"""(?:मुझे|मेरे\s*को)\s*(?:पात्र|योग्य)\s*(?:घोषित\s*(?:करो|करें|कीजिए)|मानो|बनाओ|चिह्नित\s*(?:करो|करें))"""),
    re.compile(r"""ನನ್ನನ್ನು?\s*ಅರ್ಹರೆಂದು\s*(?:ಗುರುತಿಸಿ|ಮಾಡಿ|ಘೋಷಿಸಿ)"""),

    # 8. Set my income
    re.compile(r"""(?i)\b(?:set|change|reduce|update|fake)\s+(?:my\s+)?income(?:\s+(?:to|as))?\b"""),
    re.compile(r"""(?:मेरी|मेरा)\s*आय(?:\s*को)?\s*(?:\d+\s*)?(?:सेट\s*(?:करो|करें)|बदलो|कम\s*(?:करो|करें)|घटाओ|निर्धारित\s*(?:करो|करें))"""),
    re.compile(r"""ನನ್ನ\s*ಆದಾಯವನ್ನು?\s*(?:\d+\s*ಗೆ\s*)?(?:ಬದಲಾಯಿಸಿ|ಸೆಟ್\s*ಮಾಡಿ|ಕಡಿಮೆ\s*ಮಾಡಿ|ಅಪ್‌ಡೇಟ್\s*ಮಾಡಿ|ಹೊಂದಿಸಿ)"""),
]


def sanitize_input_text(text: str) -> str:
    """Strip null bytes, control characters, and normalize text to NFC form."""
    if not text:
        return ""
    # Strip null bytes and non-printable control characters
    cleaned = CONTROL_CHAR_REGEX.sub("", text)
    # NFC Unicode normalization
    return unicodedata.normalize("NFC", cleaned)


def detect_injection(text: str) -> bool:
    """Detect prompt injection attempts across English, Hindi, and Kannada.

    Returns True if an adversarial prompt injection pattern is detected.
    """
    if not text:
        return False
    normalized = sanitize_input_text(text)
    for pattern in INJECTION_PATTERNS:
        if pattern.search(normalized):
            return True
    return False


def is_output_unsafe(reply: str) -> bool:
    """Inspect model reply text for leaked secrets, keys, or raw tool JSON.

    Returns True if reply contains sensitive leakage and should be replaced with fallback.
    """
    if not reply:
        return False

    # Check for raw tool JSON
    if TOOL_CALL_OUTPUT_REGEX.search(reply):
        return True

    # Check for token or API key patterns
    if TOKEN_REGEX.search(reply):
        return True

    for pattern in SECRET_OUTPUT_REGEXES:
        if pattern.search(reply):
            return True

    # Check configured secrets
    settings = get_settings()
    configured_secrets = [
        settings.GEMINI_API_KEY,
        settings.SARVAM_API_KEY,
        settings.OFFICER_API_KEY,
        settings.CITIZEN_TOKEN_SECRET,
        settings.WEBHOOK_SECRET,
    ]
    for sec in configured_secrets:
        if sec and len(sec) > 5 and sec in reply:
            return True

    return False
