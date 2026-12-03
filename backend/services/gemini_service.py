"""Reusable Gemini API client service for text and multimodal image requests."""

import os
import random
import time
from pathlib import Path
from typing import Any, Optional, Sequence

import httpx
import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"
DEFAULT_GEMINI_TIMEOUT_MS = 30_000
DEFAULT_MAX_RETRIES = 1
DEFAULT_RETRY_BASE_DELAY_SECONDS = 1.0

_TRANSIENT_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
_TIMEOUT_EXCEPTIONS = (TimeoutError, httpx2.TimeoutException, httpx.TimeoutException)
_TRANSPORT_EXCEPTIONS = (httpx2.HTTPError, httpx.HTTPError, OSError)


class GeminiServiceError(Exception):
    """Base exception raised by the Gemini service layer."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class GeminiConfigError(GeminiServiceError):
    """Raised when Gemini API configuration or caller inputs are invalid."""


class GeminiRateLimitError(GeminiServiceError):
    """Raised when Gemini rejects requests due to rate/quota limits (429)."""


class GeminiTimeoutError(GeminiServiceError):
    """Raised when a Gemini API request times out after retries."""


def get_gemini_settings() -> tuple[str, str, int]:
    """Read Gemini API key, model name, and millisecond timeout from environment."""
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise GeminiConfigError("GEMINI_API_KEY is not configured in .env")

    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    raw_timeout = os.getenv("GEMINI_TIMEOUT_MS", str(DEFAULT_GEMINI_TIMEOUT_MS)).strip()
    try:
        timeout_ms = int(raw_timeout)
    except ValueError as exc:
        raise GeminiConfigError(f"Invalid GEMINI_TIMEOUT_MS value: {raw_timeout}") from exc

    if timeout_ms <= 0:
        raise GeminiConfigError("GEMINI_TIMEOUT_MS must be a positive integer")

    return api_key, model, timeout_ms


def get_gemini_fallback_models(primary_model: str) -> list[str]:
    """Read deduplicated fallback Gemini model IDs from GEMINI_FALLBACK_MODELS."""
    load_dotenv(PROJECT_ROOT / ".env")
    raw = os.getenv("GEMINI_FALLBACK_MODELS", "").strip()
    if not raw:
        return []
    models: list[str] = []
    for item in raw.split(","):
        candidate = item.strip()
        if candidate and candidate != primary_model and candidate not in models:
            models.append(candidate)
    return models


def build_gemini_client(
    *,
    api_key: Optional[str] = None,
    timeout_ms: Optional[int] = None,
) -> genai.Client:
    """Create a configured google-genai Client using millisecond HttpOptions timeout."""
    env_key, _, env_timeout_ms = get_gemini_settings()
    resolved_key = (api_key or env_key).strip()
    resolved_timeout = timeout_ms if timeout_ms is not None else env_timeout_ms
    if not resolved_key:
        raise GeminiConfigError("GEMINI_API_KEY is not configured")
    if resolved_timeout <= 0:
        raise GeminiConfigError("timeout_ms must be a positive integer")
    return genai.Client(
        api_key=resolved_key,
        http_options=types.HttpOptions(timeout=resolved_timeout),
    )


def _backoff_seconds(attempt: int) -> float:
    return DEFAULT_RETRY_BASE_DELAY_SECONDS * (2**attempt) + random.uniform(0.0, 0.25)


def _map_api_error(exc: errors.APIError) -> GeminiServiceError:
    code = getattr(exc, "code", None)
    message = getattr(exc, "message", None) or str(exc)
    if code == 429:
        return GeminiRateLimitError(message, status_code=code)
    if code == 504:
        return GeminiTimeoutError(message, status_code=code)
    return GeminiServiceError(message, status_code=code)


def _generate_content(
    contents: Any,
    *,
    model: Optional[str] = None,
    system_instruction: Optional[str] = None,
    response_mime_type: Optional[str] = None,
    response_schema: Optional[Any] = None,
    temperature: Optional[float] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[genai.Client] = None,
) -> str:
    """Execute generate_content with bounded retries for transient errors and timeouts."""
    if max_retries < 0:
        raise GeminiConfigError("max_retries cannot be negative")

    _, env_model, env_timeout_ms = get_gemini_settings()
    resolved_model = (model or env_model).strip()
    if not resolved_model:
        raise GeminiConfigError("GEMINI_MODEL cannot be empty")

    active_client = client or build_gemini_client(
        timeout_ms=timeout_ms if timeout_ms is not None else env_timeout_ms
    )
    config_kwargs: dict[str, Any] = {}
    if system_instruction:
        config_kwargs["system_instruction"] = system_instruction
    if response_mime_type:
        config_kwargs["response_mime_type"] = response_mime_type
    if response_schema is not None:
        config_kwargs["response_schema"] = response_schema
    if temperature is not None:
        config_kwargs["temperature"] = temperature
    config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None

    candidate_models = [resolved_model]
    if model is None:
        candidate_models.extend(get_gemini_fallback_models(resolved_model))

    last_error: Optional[GeminiServiceError] = None
    for idx, active_model in enumerate(candidate_models):
        try:
            return _generate_with_retries(
                active_client,
                model=active_model,
                contents=contents,
                config=config,
                max_retries=max_retries,
            )
        except (GeminiRateLimitError, GeminiTimeoutError) as exc:
            last_error = exc
        except GeminiServiceError as exc:
            if exc.status_code not in _TRANSIENT_STATUS_CODES:
                raise
            last_error = exc

        if idx == len(candidate_models) - 1:
            raise last_error

    raise last_error or GeminiServiceError("Gemini request failed")


def _generate_with_retries(
    active_client: genai.Client,
    *,
    model: str,
    contents: Any,
    config: Optional[types.GenerateContentConfig],
    max_retries: int,
) -> str:
    """Execute one model call with exponential backoff on transient failures."""
    for attempt in range(max_retries + 1):
        try:
            response = active_client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
            text = (getattr(response, "text", None) or "").strip()
            if not text:
                raise GeminiServiceError("Gemini returned an empty response")
            return text
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code in _TRANSIENT_STATUS_CODES and attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise _map_api_error(exc) from exc
        except _TIMEOUT_EXCEPTIONS as exc:
            if attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise GeminiTimeoutError(f"Gemini request timed out: {exc}") from exc
        except _TRANSPORT_EXCEPTIONS as exc:
            if attempt < max_retries:
                time.sleep(_backoff_seconds(attempt))
                continue
            raise GeminiServiceError(f"Gemini transport error: {exc}") from exc

    raise GeminiServiceError("Gemini request failed after retries")


def generate_text(
    prompt: str,
    *,
    model: Optional[str] = None,
    system_instruction: Optional[str] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[genai.Client] = None,
) -> str:
    """Send a plain text prompt to Gemini and return the trimmed response text."""
    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise GeminiConfigError("Prompt must not be empty")
    return _generate_content(
        cleaned_prompt,
        model=model,
        system_instruction=system_instruction,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        client=client,
    )


def generate_from_images(
    prompt: str,
    images: Sequence[tuple[bytes, str]],
    *,
    image_labels: Optional[Sequence[str]] = None,
    model: Optional[str] = None,
    system_instruction: Optional[str] = None,
    response_mime_type: Optional[str] = None,
    response_schema: Optional[Any] = None,
    temperature: Optional[float] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[genai.Client] = None,
) -> str:
    """Send one or more raw binary images and a prompt in a single Gemini request."""
    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise GeminiConfigError("Prompt must not be empty")
    if not images:
        raise GeminiConfigError("At least one image is required")
    if image_labels is not None and len(image_labels) != len(images):
        raise GeminiConfigError("image_labels length must match images length")

    contents: list[Any] = []
    for idx, (image_bytes, mime_type) in enumerate(images):
        if not image_bytes:
            raise GeminiConfigError("image_bytes must not be empty")
        cleaned_mime = mime_type.strip().lower()
        if not cleaned_mime.startswith("image/"):
            raise GeminiConfigError(f"Unsupported image mime_type: {mime_type}")
        if image_labels is not None and image_labels[idx].strip():
            contents.append(image_labels[idx].strip())
        contents.append(types.Part.from_bytes(data=image_bytes, mime_type=cleaned_mime))

    contents.append(cleaned_prompt)
    return _generate_content(
        contents,
        model=model,
        system_instruction=system_instruction,
        response_mime_type=response_mime_type,
        response_schema=response_schema,
        temperature=temperature,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        client=client,
    )


def generate_from_image(
    prompt: str,
    image_bytes: bytes,
    *,
    mime_type: str = "image/jpeg",
    model: Optional[str] = None,
    system_instruction: Optional[str] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[genai.Client] = None,
) -> str:
    """Send raw binary image bytes alongside a prompt using types.Part.from_bytes."""
    return generate_from_images(
        prompt,
        [(image_bytes, mime_type)],
        model=model,
        system_instruction=system_instruction,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        client=client,
    )
