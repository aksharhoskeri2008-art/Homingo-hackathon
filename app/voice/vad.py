"""Voice Activity Detection (VAD) module.

Provides a lightweight, dependency-free EnergyVAD implementation based on RMS
energy per 20 ms frame for 16 kHz 16-bit mono little-endian PCM audio.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
import math
from typing import Optional
import struct

from app.core.config import Settings, get_settings


class VADEventType(str, Enum):
    SPEECH_START = "speech_start"
    SPEECH_END = "speech_end"


@dataclass
class VADEvent:
    event_type: VADEventType
    audio_pcm: Optional[bytes] = None  # Populated on SPEECH_END


class VADProvider(ABC):
    """Abstract interface for Voice Activity Detection."""

    @abstractmethod
    def process_pcm(self, pcm_bytes: bytes) -> list[VADEvent]:
        """Process arbitrary sized PCM bytes and return any triggered VAD events."""

    @abstractmethod
    def force_end_of_speech(self) -> Optional[bytes]:
        """Force end of current speech utterance and return accumulated PCM bytes, if any."""

    @abstractmethod
    def reset(self) -> None:
        """Reset internal buffers and state."""


class EnergyVAD(VADProvider):
    """RMS energy-based VAD for 16 kHz, 16-bit mono little-endian PCM audio.

    - 20 ms frame = 320 samples = 640 bytes.
    - Rejects bursts shorter than min_speech_ms as noise.
    - Emits speech_start when speech reaches min_speech_ms.
    - Emits speech_end when trailing silence reaches silence_ms, or when max_utterance_seconds is reached.
    """

    SAMPLE_RATE = 16000
    BYTES_PER_SAMPLE = 2
    FRAME_MS = 20
    SAMPLES_PER_FRAME = (SAMPLE_RATE * FRAME_MS) // 1000  # 320
    FRAME_BYTES = SAMPLES_PER_FRAME * BYTES_PER_SAMPLE  # 640

    def __init__(
        self,
        energy_threshold: Optional[float] = None,
        silence_ms: Optional[int] = None,
        min_speech_ms: Optional[int] = None,
        max_utterance_seconds: Optional[float] = None,
        settings: Optional[Settings] = None,
    ) -> None:
        cfg = settings or get_settings()
        self.energy_threshold = (
            energy_threshold if energy_threshold is not None else cfg.VAD_ENERGY_THRESHOLD
        )
        self.silence_ms = silence_ms if silence_ms is not None else cfg.VAD_SILENCE_MS
        self.min_speech_ms = min_speech_ms if min_speech_ms is not None else cfg.VAD_MIN_SPEECH_MS
        self.max_utterance_seconds = (
            max_utterance_seconds
            if max_utterance_seconds is not None
            else cfg.VAD_MAX_UTTERANCE_SECONDS
        )
        self.max_utterance_ms = int(self.max_utterance_seconds * 1000)

        # Internal buffer for arbitrary-sized chunk alignment
        self._buffer = bytearray()

        # State tracking
        self.in_speech = False
        self._candidate_frames: list[bytes] = []
        self._candidate_ms = 0
        self._speech_frames: list[bytes] = []
        self._silence_ms_count = 0
        self._total_speech_ms = 0

    @staticmethod
    def calculate_rms(frame_bytes: bytes) -> float:
        """Calculate Root Mean Square (RMS) energy of a 16-bit signed PCM frame."""
        num_samples = len(frame_bytes) // 2
        if num_samples == 0:
            return 0.0
        # Unpack signed 16-bit integers (little-endian)
        samples = struct.unpack(f"<{num_samples}h", frame_bytes)
        sum_sq = sum(s * s for s in samples)
        return math.sqrt(sum_sq / num_samples)

    def process_pcm(self, pcm_bytes: bytes) -> list[VADEvent]:
        """Process incoming raw PCM bytes, tolerating arbitrary chunk sizes and odd lengths."""
        if not pcm_bytes:
            return []

        self._buffer.extend(pcm_bytes)
        events: list[VADEvent] = []

        while len(self._buffer) >= self.FRAME_BYTES:
            frame = bytes(self._buffer[: self.FRAME_BYTES])
            del self._buffer[: self.FRAME_BYTES]

            rms = self.calculate_rms(frame)
            is_frame_speech = rms >= self.energy_threshold

            if not self.in_speech:
                if is_frame_speech:
                    self._candidate_frames.append(frame)
                    self._candidate_ms += self.FRAME_MS
                    if self._candidate_ms >= self.min_speech_ms:
                        # Genuine speech threshold reached
                        self.in_speech = True
                        events.append(VADEvent(event_type=VADEventType.SPEECH_START))
                        self._speech_frames = list(self._candidate_frames)
                        self._candidate_frames = []
                        self._candidate_ms = 0
                        self._silence_ms_count = 0
                        self._total_speech_ms = len(self._speech_frames) * self.FRAME_MS
                else:
                    # Silence encountered before reaching min_speech_ms: discard noise burst
                    if self._candidate_frames:
                        self._candidate_frames = []
                        self._candidate_ms = 0
            else:
                self._speech_frames.append(frame)
                self._total_speech_ms += self.FRAME_MS

                if is_frame_speech:
                    self._silence_ms_count = 0
                else:
                    self._silence_ms_count += self.FRAME_MS

                # Check if silence limit or max utterance length reached
                if (
                    self._silence_ms_count >= self.silence_ms
                    or self._total_speech_ms >= self.max_utterance_ms
                ):
                    accumulated_pcm = b"".join(self._speech_frames)
                    events.append(
                        VADEvent(
                            event_type=VADEventType.SPEECH_END,
                            audio_pcm=accumulated_pcm,
                        )
                    )
                    self._reset_speech_state()

        return events

    def force_end_of_speech(self) -> Optional[bytes]:
        """Force end of current speech and return accumulated PCM, or None."""
        if self.in_speech and self._speech_frames:
            pcm = b"".join(self._speech_frames)
            self._reset_speech_state()
            return pcm
        elif self._candidate_frames:
            pcm = b"".join(self._candidate_frames)
            self._reset_speech_state()
            return pcm
        return None

    def _reset_speech_state(self) -> None:
        self.in_speech = False
        self._candidate_frames = []
        self._candidate_ms = 0
        self._speech_frames = []
        self._silence_ms_count = 0
        self._total_speech_ms = 0

    def reset(self) -> None:
        """Reset all state and buffered audio."""
        self._buffer.clear()
        self._reset_speech_state()
