from functools import lru_cache
from typing import Optional, Union
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_OFFICER_API_KEY: str = "dev-officer-key"
DEFAULT_CITIZEN_TOKEN_SECRET: str = "gov-ai-citizen-jwt-secret-key-321"
DEFAULT_OFFICER_PASSWORD: str = "dev-officer-password"


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    SARVAM_API_KEY: str = ""
    DATABASE_URL: str = "sqlite+aiosqlite:///./gov_ai.db"
    OFFICER_API_KEY: str = DEFAULT_OFFICER_API_KEY
    MOCK_VOICE: bool = True
    DEMO_MODE: bool = True
    SEED_ON_START: Optional[bool] = None

    # Security & Access Control
    CITIZEN_TOKEN_SECRET: str = DEFAULT_CITIZEN_TOKEN_SECRET
    TOKEN_TTL_SECONDS: int = 3600
    OFFICER_PASSWORD: str = DEFAULT_OFFICER_PASSWORD
    OFFICER_TOKEN_TTL_SECONDS: int = 3600
    SITE_ACCESS_CODE: str = ""
    ALLOWED_ORIGINS: Union[list[str], str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]
    WS_ALLOWED_ORIGINS: str = ""
    SERVE_DEMO_UI: bool = True
    SERVE_WEB_UI: bool = True
    RATE_LIMIT_ENABLED: bool = True
    TRUST_PROXY: bool = False
    ENABLE_DOCS: Optional[bool] = None

    # LLM & Voice Budget Cost Guards (0 = unlimited)
    LLM_DAILY_CALL_LIMIT: int = 0
    VOICE_DAILY_TURN_LIMIT: int = 0

    @property
    def seed_on_start_enabled(self) -> bool:
        if self.SEED_ON_START is not None:
            return self.SEED_ON_START
        return self.DEMO_MODE

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_DOCS is not None:
            return self.ENABLE_DOCS
        return self.DEMO_MODE

    def get_ws_allowed_origins(self) -> list[str]:
        if self.WS_ALLOWED_ORIGINS and self.WS_ALLOWED_ORIGINS.strip():
            return [orig.strip() for orig in self.WS_ALLOWED_ORIGINS.split(",") if orig.strip()]
        return list(self.ALLOWED_ORIGINS)

    # Model settings with environment variable override support
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_FALLBACK_MODEL: str = ""
    SARVAM_STT_MODEL: str = "saaras:v3"
    SARVAM_TTS_MODEL: str = "bulbul:v4-flash"

    # Default Sarvam TTS speaker names per language (validated against sarvamai SDK)
    SARVAM_TTS_SPEAKER_EN: str = "aditi_en_stories"
    SARVAM_TTS_SPEAKER_HI: str = "roopa_hi_conversational"
    SARVAM_TTS_SPEAKER_KN: str = "chaitra_kn_conversation"
    SARVAM_TTS_SPEAKER_TA: str = "gokul_ta_narration"
    SARVAM_TTS_SPEAKER_TE: str = "kavitha_te_conversation"

    # Voice WebSocket & VAD Settings
    VAD_ENERGY_THRESHOLD: float = 500.0
    VAD_SILENCE_MS: int = 500
    VAD_MIN_SPEECH_MS: int = 200
    VAD_MAX_UTTERANCE_SECONDS: float = 30.0
    WS_MAX_SESSION_SECONDS: int = 600
    WS_IDLE_TIMEOUT_SECONDS: int = 60
    WS_AUTH_TIMEOUT_SECONDS: float = 5.0
    WS_MAX_FRAME_BYTES: int = 65536

    # Call Logging & Sweeper Settings
    CALL_IDLE_MINUTES: int = 30
    SWEEPER_INTERVAL_SECONDS: int = 60

    # Webhook Settings
    WEBHOOK_URL: str = ""
    WEBHOOK_SECRET: str = ""

    @model_validator(mode="after")
    def validate_base_config(self) -> "Settings":
        if isinstance(self.ALLOWED_ORIGINS, str):
            raw = self.ALLOWED_ORIGINS.strip()
            if raw.startswith("[") and raw.endswith("]"):
                import json
                try:
                    self.ALLOWED_ORIGINS = json.loads(raw)
                except Exception:
                    self.ALLOWED_ORIGINS = [orig.strip().strip("'\"") for orig in raw.strip("[]").split(",") if orig.strip()]
            else:
                self.ALLOWED_ORIGINS = [orig.strip().strip("'\"") for orig in raw.split(",") if orig.strip()]
        if self.WEBHOOK_URL and not self.WEBHOOK_SECRET:
            raise ValueError("WEBHOOK_SECRET is required when WEBHOOK_URL is set.")
        if not self.DEMO_MODE:
            if self.OFFICER_API_KEY == DEFAULT_OFFICER_API_KEY:
                raise ValueError(
                    f"Production startup error: OFFICER_API_KEY cannot equal default built-in key '{DEFAULT_OFFICER_API_KEY}' when DEMO_MODE=false."
                )
            if self.CITIZEN_TOKEN_SECRET == DEFAULT_CITIZEN_TOKEN_SECRET:
                raise ValueError(
                    "Production startup error: CITIZEN_TOKEN_SECRET cannot equal default built-in secret when DEMO_MODE=false."
                )
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def validate_production_startup(settings: Settings, raise_on_error: bool = True) -> list[str]:
    """Validate all required production configurations when DEMO_MODE is False.

    Returns list of error messages. If raise_on_error is True and errors exist,
    raises RuntimeError with an aggregated error message.
    """
    errors: list[str] = []
    if settings.DEMO_MODE:
        return errors

    if not settings.GEMINI_API_KEY:
        errors.append("GEMINI_API_KEY is required in production mode (DEMO_MODE=false).")

    if not settings.MOCK_VOICE and not settings.SARVAM_API_KEY:
        errors.append("SARVAM_API_KEY is required in production mode when MOCK_VOICE=false.")

    if settings.OFFICER_API_KEY == DEFAULT_OFFICER_API_KEY:
        errors.append(f"OFFICER_API_KEY cannot equal the default key '{DEFAULT_OFFICER_API_KEY}' in production.")

    if settings.CITIZEN_TOKEN_SECRET == DEFAULT_CITIZEN_TOKEN_SECRET:
        errors.append("CITIZEN_TOKEN_SECRET cannot equal the default secret in production.")

    if settings.OFFICER_PASSWORD == DEFAULT_OFFICER_PASSWORD:
        errors.append(f"OFFICER_PASSWORD cannot equal the default password '{DEFAULT_OFFICER_PASSWORD}' in production.")

    if len(settings.OFFICER_PASSWORD) < 12:
        errors.append("OFFICER_PASSWORD must be at least 12 characters in production.")

    if settings.WEBHOOK_URL and not settings.WEBHOOK_URL.startswith("https://"):
        errors.append("WEBHOOK_URL must use https:// in production mode.")

    if any("*" in origin for origin in settings.ALLOWED_ORIGINS):
        errors.append("ALLOWED_ORIGINS cannot contain wildcard '*' in production mode.")

    if errors and raise_on_error:
        aggregated = "\n  - " + "\n  - ".join(errors)
        raise RuntimeError(f"Production startup validation failed with {len(errors)} error(s):{aggregated}")

    return errors


@lru_cache
def get_settings() -> Settings:
    return Settings()
