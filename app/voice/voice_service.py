"""VoiceService: high-level speech-to-text and text-to-speech orchestration."""

from __future__ import annotations

import base64
import io
import logging
import re
from typing import Optional
import wave

from app.core.config import Settings, get_settings
from app.voice.providers import (
    STTProvider,
    TTSProvider,
    VoiceError,
    get_stt_provider,
    get_tts_provider,
)

logger = logging.getLogger(__name__)


def is_wav_bytes(data: bytes) -> bool:
    """Check if binary data begins with the RIFF....WAVE header."""
    return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"


def split_into_sentences(text: str, max_chars: int = 500) -> list[str]:
    """Split text on sentence boundaries (., ?, !, Devanagari danda । and newlines).

    Groups sentences into chunks that do not exceed max_chars.
    If an individual sentence exceeds max_chars, it is subdivided by words/whitespace.
    """
    if not text or not text.strip():
        return []

    # Regex splits on sentence endings keeping delimiters: . ? ! । (\u0964) and newlines
    raw_sentences = re.split(r"(?<=[.?!।\n])\s*", text.strip())

    chunks: list[str] = []
    current_chunk: list[str] = []
    current_len = 0

    for sentence in raw_sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        if len(sentence) > max_chars:
            # Flush current chunk
            if current_chunk:
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_len = 0

            # Subdivide long sentence by words
            words = sentence.split()
            sub_chunk: list[str] = []
            sub_len = 0
            for w in words:
                word_add = len(w) + (1 if sub_chunk else 0)
                if sub_len + word_add <= max_chars:
                    sub_chunk.append(w)
                    sub_len += word_add
                else:
                    if sub_chunk:
                        chunks.append(" ".join(sub_chunk))
                    if len(w) > max_chars:
                        for i in range(0, len(w), max_chars):
                            chunks.append(w[i : i + max_chars])
                        sub_chunk = []
                        sub_len = 0
                    else:
                        sub_chunk = [w]
                        sub_len = len(w)
            if sub_chunk:
                chunks.append(" ".join(sub_chunk))
            continue

        additional_len = len(sentence) + (1 if current_chunk else 0)
        if current_len + additional_len <= max_chars:
            current_chunk.append(sentence)
            current_len += additional_len
        else:
            chunks.append(" ".join(current_chunk))
            current_chunk = [sentence]
            current_len = len(sentence)

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return [c for c in chunks if c.strip()]


def concatenate_wav_base64_chunks(chunks_base64: list[str]) -> tuple[str, bool]:
    """Check if all base64 chunks are WAV audio.

    If all are WAV, concatenates their PCM frames into one valid WAV file.
    Returns (result_base64, is_all_wav).
    """
    if not chunks_base64:
        return "", False

    decoded_chunks: list[bytes] = []
    for c in chunks_base64:
        try:
            b = base64.b64decode(c)
            if not is_wav_bytes(b):
                return chunks_base64[0], False
            decoded_chunks.append(b)
        except Exception:
            return chunks_base64[0], False

    try:
        first_buf = io.BytesIO(decoded_chunks[0])
        with wave.open(first_buf, "rb") as wf:
            params = wf.getparams()
            frames = [wf.readframes(wf.getnframes())]

        for chunk_bytes in decoded_chunks[1:]:
            buf = io.BytesIO(chunk_bytes)
            with wave.open(buf, "rb") as wf:
                frames.append(wf.readframes(wf.getnframes()))

        out_buf = io.BytesIO()
        with wave.open(out_buf, "wb") as out_wf:
            out_wf.setparams(params)
            for f in frames:
                out_wf.writeframes(f)

        return base64.b64encode(out_buf.getvalue()).decode("utf-8"), True
    except Exception as exc:
        logger.warning("WAV concatenation failed: %s", exc)
        return chunks_base64[0], False


class VoiceService:
    def __init__(
        self,
        settings: Optional[Settings] = None,
        stt_provider: Optional[STTProvider] = None,
        tts_provider: Optional[TTSProvider] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.stt_provider = stt_provider or get_stt_provider(self.settings)
        self.tts_provider = tts_provider or get_tts_provider(self.settings)

    async def speech_to_text(
        self,
        audio_bytes: bytes,
        filename: str = "audio.wav",
        lang: Optional[str] = None,
        mock_transcript: Optional[str] = None,
    ) -> str:
        """Transcribe speech audio bytes into text via configured STT provider."""
        return await self.stt_provider.transcribe(
            audio_bytes=audio_bytes,
            filename=filename,
            lang=lang,
            mock_transcript=mock_transcript,
        )

    async def text_to_speech(
        self,
        text: str,
        lang: Optional[str] = None,
        max_chars: int = 500,
    ) -> tuple[str, Optional[list[str]], str, Optional[str]]:
        """Synthesize text into speech audio chunks with sentence boundary splitting.

        Returns:
            tuple[str, Optional[list[str]], str, Optional[str]]:
                (audio_base64, audio_chunks, audio_format, tts_error)
        """
        chunks = split_into_sentences(text, max_chars=max_chars)
        if not chunks:
            chunks = [text] if text else []

        if not chunks:
            return "", None, "wav", None

        synthesized_chunks: list[str] = []
        tts_error: Optional[str] = None

        for chunk in chunks:
            try:
                audio_b64 = await self.tts_provider.synthesize(chunk, lang=lang)
                if audio_b64:
                    synthesized_chunks.append(audio_b64)
            except VoiceError as ve:
                logger.warning("TTS synthesis error on chunk: %s", ve)
                tts_error = ve.code
                break
            except Exception as exc:
                logger.warning("TTS unexpected synthesis error: %s", exc)
                tts_error = "TTS_FAILED"
                break

        if not synthesized_chunks:
            # Live mode failure returns empty audio plus tts_error
            return "", None, "wav", (tts_error or "TTS_FAILED")

        if len(synthesized_chunks) == 1:
            raw_bytes = base64.b64decode(synthesized_chunks[0])
            fmt = "wav" if is_wav_bytes(raw_bytes) else "mp3"
            return synthesized_chunks[0], None, fmt, None

        # Multiple chunks: attempt WAV concatenation
        combined_b64, is_all_wav = concatenate_wav_base64_chunks(synthesized_chunks)
        if is_all_wav:
            return combined_b64, None, "wav", None

        # Non-wav chunks: return list in audio_chunks and first chunk in audio_base64
        return synthesized_chunks[0], synthesized_chunks, "mp3", None
