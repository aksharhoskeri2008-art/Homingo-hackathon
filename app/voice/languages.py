"""Language definitions and mappings for Sarvam STT and TTS."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LanguageInfo:
    code: str
    sarvam_code: str
    display_name: str
    default_speaker: str


def get_default_languages() -> dict[str, LanguageInfo]:
    settings = get_settings()
    return {
        "en": LanguageInfo(
            code="en",
            sarvam_code="en-IN",
            display_name="English",
            default_speaker=settings.SARVAM_TTS_SPEAKER_EN,
        ),
        "hi": LanguageInfo(
            code="hi",
            sarvam_code="hi-IN",
            display_name="Hindi",
            default_speaker=settings.SARVAM_TTS_SPEAKER_HI,
        ),
        "kn": LanguageInfo(
            code="kn",
            sarvam_code="kn-IN",
            display_name="Kannada",
            default_speaker=settings.SARVAM_TTS_SPEAKER_KN,
        ),
        "ta": LanguageInfo(
            code="ta",
            sarvam_code="ta-IN",
            display_name="Tamil",
            default_speaker=settings.SARVAM_TTS_SPEAKER_TA,
        ),
        "te": LanguageInfo(
            code="te",
            sarvam_code="te-IN",
            display_name="Telugu",
            default_speaker=settings.SARVAM_TTS_SPEAKER_TE,
        ),
    }


LANGUAGES: dict[str, LanguageInfo] = get_default_languages()


def get_language_info(lang: Optional[str]) -> LanguageInfo:
    """Resolve language info for the given language code with safe fallback to 'en'.

    Logs a warning if an unsupported or unknown language code is supplied.
    """
    if not lang or not lang.strip():
        return LANGUAGES["en"]

    clean_code = lang.strip().lower().split("-")[0].split("_")[0]
    if clean_code in LANGUAGES:
        return LANGUAGES[clean_code]

    logger.warning("Unsupported or unknown language code '%s'. Falling back to 'en'.", lang)
    return LANGUAGES["en"]
