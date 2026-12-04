from typing import Any
from pydantic import BaseModel, Field


class HealthCheckResponse(BaseModel):
    status: str = Field(..., description="Service health indicator", examples=["ok"])
    db: str = Field("connected", description="Database connection status", examples=["connected"])


class HealthLiveResponse(BaseModel):
    status: str = Field("live", description="Liveness status", examples=["live"])


class HealthReadyResponse(BaseModel):
    status: str = Field("ready", description="Readiness status", examples=["ready"])
    database: str = Field("connected", description="Database connection status", examples=["connected"])
    background_tasks: int = Field(0, description="Active background task count", examples=[0])
    call_sweeper: bool = Field(True, description="Whether call sweeper is running", examples=[True])


class HealthDepsResponse(BaseModel):
    mock_voice: bool = Field(..., description="Whether mock voice provider is active", examples=[True])
    demo_mode: bool = Field(..., description="Whether demo mode is active", examples=[True])
    configured_models: dict[str, str] = Field(..., description="Configured LLM and voice models")
    api_keys_set: dict[str, bool] = Field(..., description="Non-sensitive boolean indicator of API key presence")
    supported_languages: list[str] = Field(..., description="List of supported language codes", examples=[["en", "hi", "kn", "ta", "te"]])
    installed_versions: dict[str, str] = Field(..., description="Versions of critical SDK dependencies")
    gemini_circuit_breaker: dict[str, Any] = Field(
        default_factory=dict,
        description="Circuit breaker status for Gemini resilience (state, failure_count, is_available)",
    )
    cost_guard: dict[str, Any] = Field(
        default_factory=dict,
        description="Daily cost guard stats for LLM and voice limits and usage",
    )
