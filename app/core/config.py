from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_OFFICER_API_KEY: str = "dev-officer-key"
DEFAULT_CITIZEN_TOKEN_SECRET: str = "gov-ai-citizen-jwt-secret-key-321"


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    SARVAM_API_KEY: str = ""
    DATABASE_URL: str = "sqlite+aiosqlite:///./gov_ai.db"
    OFFICER_API_KEY: str = DEFAULT_OFFICER_API_KEY
    MOCK_VOICE: bool = True
    DEMO_MODE: bool = True

    # Security & Access Control
    CITIZEN_TOKEN_SECRET: str = DEFAULT_CITIZEN_TOKEN_SECRET
    TOKEN_TTL_SECONDS: int = 3600
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    # Model settings with environment variable override support
    GEMINI_MODEL: str = "gemini-3.8-flash"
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
    def validate_production_secrets(self) -> "Settings":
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
