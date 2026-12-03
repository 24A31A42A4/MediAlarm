"""Reusable Sarvam AI voice guidance service for elderly medicine reminders."""

import binascii
import hashlib
import os
import random
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

import httpx
from dotenv import load_dotenv
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError as SarvamSdkApiError

from backend.database.db import register_voice_record
from backend.database.schemas import LanguagePreference

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_SARVAM_TTS_MODEL = "bulbul:v4-flash"
DEFAULT_SARVAM_TIMEOUT_MS = 30_000
DEFAULT_MAX_RETRIES = 1
DEFAULT_RETRY_BASE_DELAY_SECONDS = 1.0
MAX_TTS_CHARACTERS = 2500

_TTS_AUDIO_CACHE: dict[tuple[str, str, str, str, str, float], bytes] = {}

_TRANSIENT_STATUS_CODES = frozenset({429, 500, 502, 503, 504})

_SARVAM_LANGUAGE_CODES: dict[LanguagePreference, str] = {
    LanguagePreference.ENGLISH: "en-IN",
    LanguagePreference.HINDI: "hi-IN",
    LanguagePreference.TELUGU: "te-IN",
}

_DEFAULT_SPEAKERS: dict[LanguagePreference, str] = {
    LanguagePreference.ENGLISH: "ishita_en_medical",
    LanguagePreference.HINDI: "ritu_hi_medical",
    LanguagePreference.TELUGU: "kavitha_te_conversation",
}


class SarvamServiceError(Exception):
    """Base exception raised by the Sarvam voice service."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SarvamConfigError(SarvamServiceError):
    """Raised when Sarvam configuration or caller inputs are invalid."""


class SarvamRateLimitError(SarvamServiceError):
    """Raised when Sarvam rejects requests due to rate/quota limits (429)."""


class SarvamTimeoutError(SarvamServiceError):
    """Raised when a Sarvam API request times out after retries."""


def get_sarvam_settings() -> tuple[str, str, int]:
    """Read Sarvam API key, TTS model name, and millisecond timeout from environment."""
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("SARVAM_API_KEY", "").strip()
    if not api_key:
        raise SarvamConfigError("SARVAM_API_KEY is not configured in .env")

    model = (
        os.getenv("SARVAM_TTS_MODEL", DEFAULT_SARVAM_TTS_MODEL).strip()
        or DEFAULT_SARVAM_TTS_MODEL
    )
    raw_timeout = os.getenv("SARVAM_TIMEOUT_MS", str(DEFAULT_SARVAM_TIMEOUT_MS)).strip()
    try:
        timeout_ms = int(raw_timeout)
    except ValueError as exc:
        raise SarvamConfigError(f"Invalid SARVAM_TIMEOUT_MS value: {raw_timeout}") from exc

    if timeout_ms <= 0:
        raise SarvamConfigError("SARVAM_TIMEOUT_MS must be a positive integer")

    return api_key, model, timeout_ms


def build_sarvam_client(
    *,
    api_key: Optional[str] = None,
    timeout_ms: Optional[int] = None,
) -> SarvamAI:
    """Create a configured SarvamAI SDK client."""
    env_key, _, env_timeout_ms = get_sarvam_settings()
    resolved_key = (api_key or env_key).strip()
    resolved_timeout_ms = timeout_ms if timeout_ms is not None else env_timeout_ms
    if not resolved_key:
        raise SarvamConfigError("SARVAM_API_KEY is not configured")
    if resolved_timeout_ms <= 0:
        raise SarvamConfigError("timeout_ms must be a positive integer")
    return SarvamAI(
        api_subscription_key=resolved_key,
        timeout=resolved_timeout_ms / 1000.0,
    )


def resolve_sarvam_language(
    language: LanguagePreference | str = LanguagePreference.ENGLISH,
) -> tuple[LanguagePreference, str]:
    """Map app language preference ('en', 'hi', 'te') to Sarvam BCP-47 code."""
    try:
        pref = (
            language
            if isinstance(language, LanguagePreference)
            else LanguagePreference(str(language).strip().lower())
        )
    except ValueError as exc:
        raise SarvamConfigError(f"Unsupported language preference: {language}") from exc
    return pref, _SARVAM_LANGUAGE_CODES[pref]


def _backoff_seconds(attempt: int) -> float:
    return DEFAULT_RETRY_BASE_DELAY_SECONDS * (2**attempt) + random.uniform(0.0, 0.25)


def _map_sdk_error(exc: SarvamSdkApiError) -> SarvamServiceError:
    status_code = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    message = str(body) if body else str(exc)
    if status_code == 429:
        return SarvamRateLimitError(message, status_code=429)
    if status_code == 504:
        return SarvamTimeoutError(message, status_code=504)
    return SarvamServiceError(message, status_code=status_code)


def synthesize_speech(
    text: str,
    *,
    language: LanguagePreference | str = LanguagePreference.ENGLISH,
    speaker: Optional[str] = None,
    model: Optional[str] = None,
    output_audio_codec: str = "wav",
    pace: float = 0.95,
    use_cache: bool = True,
    medicine_id: Optional[int] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[Any] = None,
) -> bytes:
    """Convert reminder text into raw audio bytes via Sarvam TTS with audio caching."""
    cleaned_text = text.strip()
    if not cleaned_text:
        raise SarvamConfigError("Text must not be empty")
    if len(cleaned_text) > MAX_TTS_CHARACTERS:
        raise SarvamConfigError(f"Text exceeds {MAX_TTS_CHARACTERS} character limit")
    if max_retries < 0:
        raise SarvamConfigError("max_retries cannot be negative")

    pref, language_code = resolve_sarvam_language(language)
    _, env_model, env_timeout_ms = get_sarvam_settings()
    resolved_model = (model or env_model).strip()
    if not resolved_model:
        raise SarvamConfigError("SARVAM_TTS_MODEL cannot be empty")
    resolved_speaker = (speaker or _DEFAULT_SPEAKERS[pref]).strip()

    cache_key = (
        cleaned_text,
        language_code,
        resolved_model,
        resolved_speaker,
        output_audio_codec,
        pace,
    )
    db_cache_key = hashlib.sha256(
        "|".join(str(part) for part in cache_key).encode("utf-8")
    ).hexdigest()
    if use_cache and cache_key in _TTS_AUDIO_CACHE:
        return _TTS_AUDIO_CACHE[cache_key]

    active_client = client or build_sarvam_client(
        timeout_ms=timeout_ms if timeout_ms is not None else env_timeout_ms
    )

    for attempt in range(max_retries + 1):
        try:
            response = active_client.text_to_speech.convert(
                text=cleaned_text,
                language_code=language_code,
                speaker=resolved_speaker,
                model=resolved_model,
                output_audio_codec=output_audio_codec,
                pace=pace,
                enable_cached_responses=use_cache,
            )
            chunks = getattr(response, "audios", None) or []
            if not chunks:
                raise SarvamServiceError("Sarvam TTS returned no audio chunks")
            try:
                audio_bytes = b"".join(binascii.a2b_base64(chunk) for chunk in chunks)
            except (binascii.Error, TypeError) as exc:
                raise SarvamServiceError(f"Invalid audio chunk payload: {exc}") from exc
            if not audio_bytes:
                raise SarvamServiceError("Sarvam TTS returned empty audio")
            if use_cache:
                _TTS_AUDIO_CACHE[cache_key] = audio_bytes
                try:
                    register_voice_record(
                        db_cache_key,
                        pref.value,
                        mime_type=f"audio/{output_audio_codec}",
                        medicine_id=medicine_id,
                    )
                except sqlite3.Error:
                    pass
            return audio_bytes
        except SarvamSdkApiError as exc:
            code = getattr(exc, "status_code", None)
            if code in _TRANSIENT_STATUS_CODES and attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise _map_sdk_error(exc) from exc
        except (TimeoutError, httpx.TimeoutException) as exc:
            if attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise SarvamTimeoutError(f"Sarvam TTS request timed out: {exc}") from exc
        except (httpx.HTTPError, OSError) as exc:
            if attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise SarvamServiceError(f"Sarvam TTS transport error: {exc}") from exc

    raise SarvamServiceError("Sarvam TTS request failed after retries")
