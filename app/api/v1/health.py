"""Health and dependency diagnostics endpoint."""

from __future__ import annotations

from importlib import metadata
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.cost_guard import cost_guard
from app.core.rate_limit import rate_limit
from app.core.security import require_officer_key
from app.db.session import get_db
from app.schemas.error import make_error_responses
from app.schemas.health import (
    HealthCheckResponse,
    HealthDepsResponse,
    HealthLiveResponse,
    HealthReadyResponse,
)
from app.services.background import get_background_task_count
from app.services.call_sweeper import is_sweeper_running
from app.services.gemini_resilience import get_circuit_breaker
from app.voice.languages import LANGUAGES

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Health and database connectivity check",
    tags=["health"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(429, 503),
)
@router.get(
    "/api/v1/health",
    response_model=HealthCheckResponse,
    summary="Health and database connectivity check (v1)",
    tags=["health"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(429, 503),
)
async def health_check(
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health database check failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

    return {"status": "ok", "db": "connected"}


@router.get(
    "/api/v1/health/live",
    response_model=HealthLiveResponse,
    summary="Kubernetes liveness probe endpoint",
    tags=["health"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(429),
)
async def health_live() -> dict[str, str]:
    return {"status": "live"}


@router.get(
    "/health/ready",
    response_model=HealthReadyResponse,
    summary="Readiness check verifying database and background tasks",
    tags=["health"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(429, 503),
)
@router.get(
    "/api/v1/health/ready",
    response_model=HealthReadyResponse,
    summary="Readiness check verifying database and background tasks (v1)",
    tags=["health"],
    dependencies=[Depends(rate_limit("public", 60, 60, "ip"))],
    responses=make_error_responses(429, 503),
)
async def health_ready(
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health ready database check failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

    return {
        "status": "ready",
        "database": "connected",
        "background_tasks": get_background_task_count(),
        "call_sweeper": is_sweeper_running(),
    }


@router.get(
    "/api/v1/health/deps",
    response_model=HealthDepsResponse,
    dependencies=[
        Depends(require_officer_key),
        Depends(rate_limit("officer", 120, 60, "officer")),
    ],
    summary="Platform dependencies, model configurations, and non-sensitive key status",
    tags=["health"],
    responses=make_error_responses(401, 403, 429),
)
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
            "GEMINI_FALLBACK_MODEL": settings.GEMINI_FALLBACK_MODEL,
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
        gemini_circuit_breaker=get_circuit_breaker().get_state(),
        cost_guard=cost_guard.get_stats(),
    )
