"""Health and dependency diagnostics endpoint."""

from __future__ import annotations

from importlib import metadata

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.security import require_officer_key
from app.voice.languages import LANGUAGES

router = APIRouter(prefix="/api/v1/health", tags=["Health & Diagnostics"])


class HealthDepsResponse(BaseModel):
    mock_voice: bool
    demo_mode: bool
    configured_models: dict[str, str]
    api_keys_set: dict[str, bool]
    supported_languages: list[str]
    installed_versions: dict[str, str]


@router.get("/deps", response_model=HealthDepsResponse, dependencies=[Depends(require_officer_key)])
async def get_health_deps() -> HealthDepsResponse:
    """Return platform dependencies, model configurations, and non-sensitive key status.

    Protected by officer key. Never returns key values or calls paid external APIs.
    """
    settings = get_settings()

    sarvamai_version = "unknown"
    try:
        sarvamai_version = metadata.version("sarvamai")
    except Exception:
        pass

    google_genai_version = "unknown"
    try:
        google_genai_version = metadata.version("google-genai")
    except Exception:
        pass

    return HealthDepsResponse(
        mock_voice=settings.MOCK_VOICE,
        demo_mode=settings.DEMO_MODE,
        configured_models={
            "GEMINI_MODEL": settings.GEMINI_MODEL,
            "SARVAM_STT_MODEL": settings.SARVAM_STT_MODEL,
            "SARVAM_TTS_MODEL": settings.SARVAM_TTS_MODEL,
        },
        api_keys_set={
            "GEMINI_API_KEY": bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip()),
            "SARVAM_API_KEY": bool(settings.SARVAM_API_KEY and settings.SARVAM_API_KEY.strip()),
            "OFFICER_API_KEY": bool(settings.OFFICER_API_KEY and settings.OFFICER_API_KEY.strip()),
            "CITIZEN_TOKEN_SECRET": bool(settings.CITIZEN_TOKEN_SECRET and settings.CITIZEN_TOKEN_SECRET.strip()),
        },
        supported_languages=list(LANGUAGES.keys()),
        installed_versions={
            "sarvamai": sarvamai_version,
            "google-genai": google_genai_version,
        },
    )
