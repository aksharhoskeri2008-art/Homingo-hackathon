"""Provider interfaces and implementations for Speech-to-Text and Text-to-Speech."""

from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
import io
import logging
from typing import Optional
import wave

from app.core.config import Settings, get_settings
from app.voice.languages import get_language_info

logger = logging.getLogger(__name__)


class VoiceError(Exception):
    """Exception raised on speech processing errors."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message


def generate_mock_wav_bytes() -> bytes:
    """Generate a valid, deterministic 16-bit PCM WAV audio byte buffer (0.5s)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)  # mono
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(16000)  # 16kHz
        wf.writeframes(b"\x00\x00" * 4000)
    return buf.getvalue()


def generate_mock_wav_base64() -> str:
    """Generate a valid, deterministic 16-bit PCM WAV audio base64 string."""
    import base64

    return base64.b64encode(generate_mock_wav_bytes()).decode("utf-8")


class STTProvider(ABC):
    @abstractmethod
    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        lang: Optional[str] = None,
        mock_transcript: Optional[str] = None,
    ) -> str:
        """Transcribe speech audio bytes into text."""


class TTSProvider(ABC):
    @abstractmethod
    async def synthesize(
        self,
        text: str,
        lang: Optional[str] = None,
    ) -> str:
        """Synthesize text into a single base64 audio string."""


class MockSTT(STTProvider):
    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        lang: Optional[str] = None,
        mock_transcript: Optional[str] = None,
    ) -> str:
        if mock_transcript:
            return mock_transcript

        lower_fn = filename.lower()
        if "pension" in lower_fn:
            return "Am I eligible for senior pension?"
        elif "ration" in lower_fn or "bpl" in lower_fn:
            return "Check eligibility for ration bpl scheme"
        elif "scholarship" in lower_fn or "merit" in lower_fn:
            return "Am I eligible for post matric merit scholarship?"
        elif "confirm" in lower_fn or "yes" in lower_fn:
            return "Yes, please confirm and submit my application."
        elif "vault" in lower_fn:
            return "What documents are in my vault?"

        return "What schemes are available for me?"


class ScriptedMockSTT(STTProvider):
    """Scripted Mock STT for WebSocket mock sessions.

    Rotates through a scripted list of utterances per session:
    1) "What schemes are available for me?"
    2) "apply for housing subsidy"
    3) "yes"
    Resets per session.
    """

    DEFAULT_SCRIPT = [
        "What schemes are available for me?",
        "apply for housing subsidy",
        "yes",
    ]

    def __init__(self, script: Optional[list[str]] = None) -> None:
        self.script = list(script) if script is not None else list(self.DEFAULT_SCRIPT)
        self.index = 0

    def reset(self) -> None:
        self.index = 0

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        lang: Optional[str] = None,
        mock_transcript: Optional[str] = None,
    ) -> str:
        if mock_transcript:
            return mock_transcript

        if not self.script:
            return "What schemes are available for me?"

        utterance = self.script[self.index % len(self.script)]
        self.index += 1
        return utterance


class MockTTS(TTSProvider):
    async def synthesize(
        self,
        text: str,
        lang: Optional[str] = None,
    ) -> str:
        return generate_mock_wav_base64()


class SarvamSTT(STTProvider):
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        lang: Optional[str] = None,
        mock_transcript: Optional[str] = None,  # Ignored when MOCK_VOICE=false
    ) -> str:
        if not self.settings.SARVAM_API_KEY or not self.settings.SARVAM_API_KEY.strip():
            logger.error("Sarvam STT failed: SARVAM_API_KEY is not configured")
            raise VoiceError(code="STT_FAILED", message="SARVAM_API_KEY is not configured")

        lang_info = get_language_info(lang)
        sarvam_lang_code = lang_info.sarvam_code

        try:
            from sarvamai import AsyncSarvamAI

            client = AsyncSarvamAI(
                api_subscription_key=self.settings.SARVAM_API_KEY,
                timeout=10.0,
            )

            # 10s non-blocking timeout
            response = await asyncio.wait_for(
                client.speech_to_text.transcribe(
                    file=(filename, audio_bytes),
                    model=self.settings.SARVAM_STT_MODEL,
                    language_code=sarvam_lang_code,
                ),
                timeout=10.0,
            )

            if not response or not response.transcript or not response.transcript.strip():
                logger.error("Sarvam STT returned empty transcript")
                raise VoiceError(code="STT_FAILED", message="Empty transcript returned from STT")

            return response.transcript.strip()

        except VoiceError:
            raise
        except Exception as exc:
            logger.error("Sarvam STT call failed: %s", exc)
            raise VoiceError(code="STT_FAILED", message=str(exc)) from exc


class SarvamTTS(TTSProvider):
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    async def synthesize(
        self,
        text: str,
        lang: Optional[str] = None,
    ) -> str:
        if not self.settings.SARVAM_API_KEY or not self.settings.SARVAM_API_KEY.strip():
            logger.error("Sarvam TTS failed: SARVAM_API_KEY is not configured")
            raise VoiceError(code="TTS_FAILED", message="SARVAM_API_KEY is not configured")

        lang_info = get_language_info(lang)
        sarvam_lang_code = lang_info.sarvam_code
        speaker = lang_info.default_speaker

        try:
            from sarvamai import AsyncSarvamAI

            client = AsyncSarvamAI(
                api_subscription_key=self.settings.SARVAM_API_KEY,
                timeout=10.0,
            )

            # 10s non-blocking timeout
            response = await asyncio.wait_for(
                client.text_to_speech.convert(
                    text=text,
                    language_code=sarvam_lang_code,
                    model=self.settings.SARVAM_TTS_MODEL,
                    speaker=speaker,
                ),
                timeout=10.0,
            )

            if not response or not response.audios:
                logger.error("Sarvam TTS returned no audio")
                raise VoiceError(code="TTS_FAILED", message="No audio returned from TTS")

            return response.audios[0]

        except VoiceError:
            raise
        except Exception as exc:
            logger.error("Sarvam TTS call failed: %s", exc)
            raise VoiceError(code="TTS_FAILED", message=str(exc)) from exc


def get_stt_provider(settings: Optional[Settings] = None) -> STTProvider:
    cfg = settings or get_settings()
    if cfg.MOCK_VOICE:
        return MockSTT()
    return SarvamSTT(cfg)


def get_tts_provider(settings: Optional[Settings] = None) -> TTSProvider:
    cfg = settings or get_settings()
    if cfg.MOCK_VOICE:
        return MockTTS()
    return SarvamTTS(cfg)
