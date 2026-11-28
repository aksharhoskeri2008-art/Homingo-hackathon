"""Diagnostic utility to verify live Gemini and Sarvam AI models and speaker voices.

Usage:
    python scripts/check_models.py

Verifies GEMINI_MODEL, SARVAM_STT_MODEL, SARVAM_TTS_MODEL and the TTS speaker
for each supported language (en, hi, kn, ta, te).
Exits with code 0 if all model checks succeed, or non-zero on any failure.
Never outputs API keys or credentials.
"""

from __future__ import annotations

import asyncio
import io
from pathlib import Path
import sys
import wave

# Ensure repository root is on sys.path
_repo_root = str(Path(__file__).resolve().parent.parent)
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from app.core.config import get_settings
from app.services.gemini_resilience import classify_gemini_error, sanitize_text
from app.voice.languages import LANGUAGES, get_language_info


def generate_one_second_silence() -> bytes:
    """Generate 1 second of 16kHz mono 16-bit PCM silence in WAV format."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 16000)
    return buf.getvalue()


async def check_gemini_model(gemini_key: str, model_name: str) -> str:
    """Verify Gemini model availability using google-genai SDK.

    Returns:
        "OK": Responding successfully.
        "WARN": Transient failure (e.g. 503 high demand), not a configuration failure.
        "FAIL": Unrecoverable auth/model-not-found/sdk error or persistent failure.
    """
    if not gemini_key or not gemini_key.strip():
        print(f"[FAIL] GEMINI_MODEL ({model_name}): GEMINI_API_KEY is not configured")
        return "FAIL"

    try:
        from google import genai
    except Exception as exc:
        print(f"[FAIL] GEMINI_MODEL ({model_name}): [SDK_USAGE] Could not import google.genai: {sanitize_text(str(exc))}")
        return "FAIL"

    client = genai.Client(api_key=gemini_key.strip())

    async def _try_call() -> bool:
        response = await asyncio.to_thread(
            client.models.generate_content,
            model=model_name,
            contents="ping",
        )
        return bool(response and response.text is not None)

    # Initial attempt
    try:
        ok = await _try_call()
        if ok:
            print(f"[OK]   GEMINI_MODEL ({model_name}): Available and responding")
            return "OK"
        else:
            print(f"[FAIL] GEMINI_MODEL ({model_name}): Empty response from model")
            return "FAIL"
    except Exception as initial_exc:
        exc: Exception = initial_exc
        category = classify_gemini_error(exc)

        # Check for SDK usage errors
        if isinstance(exc, (TypeError, AttributeError, NameError)):
            err_msg = sanitize_text(str(exc))
            print(f"[FAIL] GEMINI_MODEL ({model_name}): [SDK_USAGE] {err_msg}")
            return "FAIL"

        if category in ("AUTH", "MODEL_NOT_FOUND"):
            err_msg = sanitize_text(str(exc))
            print(f"[FAIL] GEMINI_MODEL ({model_name}): [{category}] {err_msg}")
            return "FAIL"

        if category == "TRANSIENT":
            # Retry transient failure 3 times with 5s pauses
            max_retries = 3
            retry_pause = 5.0
            print(
                f"[INFO] GEMINI_MODEL ({model_name}): Transient issue encountered ({sanitize_text(str(exc))[:60]}...). "
                f"Retrying up to {max_retries} times with {int(retry_pause)}s pauses..."
            )
            for attempt in range(1, max_retries + 1):
                await asyncio.sleep(retry_pause)
                try:
                    ok = await _try_call()
                    if ok:
                        print(f"[OK]   GEMINI_MODEL ({model_name}): Available and responding (succeeded on retry {attempt})")
                        return "OK"
                except Exception as retry_exc:
                    exc = retry_exc
                    category = classify_gemini_error(exc)
                    if category in ("AUTH", "MODEL_NOT_FOUND"):
                        err_msg = sanitize_text(str(exc))
                        print(f"[FAIL] GEMINI_MODEL ({model_name}): [{category}] {err_msg}")
                        return "FAIL"
                    if category != "TRANSIENT":
                        err_msg = sanitize_text(str(exc))
                        print(f"[FAIL] GEMINI_MODEL ({model_name}): [PERSISTENT_FAILURE] {err_msg}")
                        return "FAIL"

            # Still transient after all retries -> report as [WARN]
            err_msg = sanitize_text(str(exc))
            print(f"[WARN] GEMINI_MODEL ({model_name}): [TRANSIENT] {err_msg}")
            print("       Hint: Gemini service is experiencing high demand or transient issues. Retry later.")
            return "WARN"

        # Non-transient other error
        err_msg = sanitize_text(str(exc))
        print(f"[FAIL] GEMINI_MODEL ({model_name}): [PERSISTENT_FAILURE] {err_msg}")
        return "FAIL"


async def check_sarvam_stt_model(sarvam_key: str, stt_model: str) -> bool:
    """Verify Sarvam STT model using minimal 1-second silence audio."""
    if not sarvam_key or not sarvam_key.strip():
        print(f"[FAIL] SARVAM_STT_MODEL ({stt_model}): SARVAM_API_KEY is not configured")
        return False

    silence_wav = generate_one_second_silence()

    try:
        from sarvamai import AsyncSarvamAI

        client = AsyncSarvamAI(
            api_subscription_key=sarvam_key.strip(),
            timeout=10.0,
        )
        await client.speech_to_text.transcribe(
            file=("silence.wav", silence_wav),
            model=stt_model,
            language_code="hi-IN",
        )
        # Even if empty or silence detected, the model API accepted and processed the audio
        print(f"[OK]   SARVAM_STT_MODEL ({stt_model}): Transcribe endpoint responding")
        return True
    except Exception as exc:
        err_msg = str(exc).replace(sarvam_key, "[REDACTED]")
        print(f"[FAIL] SARVAM_STT_MODEL ({stt_model}): {err_msg}")
        return False


async def check_sarvam_tts_model_and_speakers(
    sarvam_key: str,
    tts_model: str,
    settings,
) -> bool:
    """Verify Sarvam TTS model and configured speaker voice for each language."""
    if not sarvam_key or not sarvam_key.strip():
        print(f"[FAIL] SARVAM_TTS_MODEL ({tts_model}): SARVAM_API_KEY is not configured")
        return False

    all_passed = True

    try:
        from sarvamai import AsyncSarvamAI

        client = AsyncSarvamAI(
            api_subscription_key=sarvam_key.strip(),
            timeout=10.0,
        )

        test_phrases = {
            "en": "Hello government services",
            "hi": "नमस्ते सरकारी सेवाएं",
            "kn": "ನಮಸ್ಕಾರ ಸರ್ಕಾರಿ ಸೇವೆಗಳು",
            "ta": "வணக்கம் அரசு சேவைகள்",
            "te": "నమస్కారం ప్రభుత్వ సేవలు",
        }

        for lang in LANGUAGES.keys():
            lang_info = get_language_info(lang)
            speaker = getattr(settings, f"SARVAM_TTS_SPEAKER_{lang.upper()}", None)
            phrase = test_phrases.get(lang, "Hello government services")

            try:
                response = await client.text_to_speech.convert(
                    text=phrase,
                    language_code=lang_info.sarvam_code,
                    model=tts_model,
                    speaker=speaker,
                )
                if response and hasattr(response, "audios") and response.audios:
                    print(f"[OK]   SARVAM_TTS_MODEL ({tts_model}) [{lang.upper()} - {speaker}]: Synthesis working")
                else:
                    print(f"[FAIL] SARVAM_TTS_MODEL ({tts_model}) [{lang.upper()} - {speaker}]: No audio returned")
                    all_passed = False
            except Exception as sub_exc:
                err_msg = str(sub_exc).replace(sarvam_key, "[REDACTED]")
                print(f"[FAIL] SARVAM_TTS_MODEL ({tts_model}) [{lang.upper()} - {speaker}]: {err_msg}")
                all_passed = False

    except Exception as exc:
        err_msg = str(exc).replace(sarvam_key, "[REDACTED]")
        print(f"[FAIL] SARVAM_TTS_MODEL ({tts_model}): {err_msg}")
        return False

    return all_passed


async def main() -> int:
    settings = get_settings()

    print("==================================================")
    print("GovAI Model & Provider Verification")
    print(f"Gemini Model:   {settings.GEMINI_MODEL}")
    print(f"Sarvam STT:     {settings.SARVAM_STT_MODEL}")
    print(f"Sarvam TTS:     {settings.SARVAM_TTS_MODEL}")
    print("==================================================")

    # 1. Gemini
    gemini_status = await check_gemini_model(settings.GEMINI_API_KEY, settings.GEMINI_MODEL)

    # 2. Sarvam STT
    stt_ok = await check_sarvam_stt_model(settings.SARVAM_API_KEY, settings.SARVAM_STT_MODEL)

    # 3. Sarvam TTS per language speaker
    tts_ok = await check_sarvam_tts_model_and_speakers(
        settings.SARVAM_API_KEY,
        settings.SARVAM_TTS_MODEL,
        settings,
    )

    print("==================================================")
    if gemini_status == "FAIL" or not stt_ok or not tts_ok:
        print("ONE OR MORE MODEL CHECKS FAILED")
        return 1
    elif gemini_status == "WARN":
        print("ALL CRITICAL CHECKS PASSED (GEMINI HAD TRANSIENT WARNING; RETRY LATER)")
        return 0
    else:
        print("ALL MODELS AND SPEAKERS VERIFIED SUCCESSFULLY")
        return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
