"""Unit tests for Gemini API configuration, multimodal inputs, retries, and errors."""

from types import SimpleNamespace

import httpx2
from google.genai import errors, types

from backend.services import gemini_service as gs


def test_gemini_config_validation(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    try:
        gs.get_gemini_settings()
        raise AssertionError("Expected GeminiConfigError for empty GEMINI_API_KEY")
    except gs.GeminiConfigError:
        pass

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "not-a-number")
    try:
        gs.get_gemini_settings()
        raise AssertionError("Expected GeminiConfigError for non-integer timeout")
    except gs.GeminiConfigError:
        pass

    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "0")
    try:
        gs.get_gemini_settings()
        raise AssertionError("Expected GeminiConfigError for non-positive timeout")
    except gs.GeminiConfigError:
        pass

    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "15000")
    key, model, timeout_ms = gs.get_gemini_settings()
    assert key == "test-key"
    assert model
    assert timeout_ms == 15000

    try:
        gs.generate_text("   ")
        raise AssertionError("Expected GeminiConfigError for blank prompt")
    except gs.GeminiConfigError:
        pass

    try:
        gs.generate_from_image("Read", b"", mime_type="image/jpeg")
        raise AssertionError("Expected GeminiConfigError for empty image_bytes")
    except gs.GeminiConfigError:
        pass

    try:
        gs.generate_from_image("Read", b"123", mime_type="application/pdf")
        raise AssertionError("Expected GeminiConfigError for non-image MIME type")
    except gs.GeminiConfigError:
        pass


def test_gemini_rate_limit_retries_then_succeeds_or_raises(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.6-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "10000")
    monkeypatch.setattr(gs.time, "sleep", lambda _secs: None)

    attempts = {"count": 0}

    class FlakyModels:
        def generate_content(self, **_kwargs):
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise errors.APIError(
                    429,
                    {"error": {"code": 429, "message": "Rate limit", "status": "RESOURCE_EXHAUSTED"}},
                )
            return SimpleNamespace(text="  OK  ")

    fake_client = SimpleNamespace(models=FlakyModels())
    result = gs.generate_text("Ping", max_retries=2, client=fake_client)
    assert result == "OK"
    assert attempts["count"] == 3

    always_429_attempts = {"count": 0}

    class ExhaustedModels:
        def generate_content(self, **_kwargs):
            always_429_attempts["count"] += 1
            raise errors.APIError(
                429,
                {"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
            )

    try:
        gs.generate_text(
            "Ping",
            max_retries=2,
            client=SimpleNamespace(models=ExhaustedModels()),
        )
        raise AssertionError("Expected GeminiRateLimitError")
    except gs.GeminiRateLimitError as exc:
        assert exc.status_code == 429
        assert always_429_attempts["count"] == 3


def test_gemini_timeout_and_non_retryable_error(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.6-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "10000")
    monkeypatch.setattr(gs.time, "sleep", lambda _secs: None)

    timeout_attempts = {"count": 0}

    class TimeoutModels:
        def generate_content(self, **_kwargs):
            timeout_attempts["count"] += 1
            raise httpx2.ReadTimeout("timed out")

    try:
        gs.generate_text(
            "Ping",
            max_retries=1,
            client=SimpleNamespace(models=TimeoutModels()),
        )
        raise AssertionError("Expected GeminiTimeoutError")
    except gs.GeminiTimeoutError:
        assert timeout_attempts["count"] == 2

    forbidden_attempts = {"count": 0}

    class ForbiddenModels:
        def generate_content(self, **_kwargs):
            forbidden_attempts["count"] += 1
            raise errors.APIError(
                403,
                {"error": {"code": 403, "message": "Forbidden", "status": "PERMISSION_DENIED"}},
            )

    try:
        gs.generate_text(
            "Ping",
            max_retries=2,
            client=SimpleNamespace(models=ForbiddenModels()),
        )
        raise AssertionError("Expected GeminiServiceError on 403")
    except gs.GeminiServiceError as exc:
        assert exc.status_code == 403
        assert forbidden_attempts["count"] == 1


def test_gemini_image_request_passes_binary_bytes(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "10000")

    captured = {}

    class CaptureModels:
        def generate_content(self, *, model, contents, config=None):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            return SimpleNamespace(text="Saw TEST 123")

    sample_bytes = b"\xff\xd8\xff\xe0fake-jpeg-bytes"
    out = gs.generate_from_image(
        "What text is shown?",
        sample_bytes,
        mime_type="image/jpeg",
        client=SimpleNamespace(models=CaptureModels()),
    )
    assert out == "Saw TEST 123"
    assert captured["model"] == "gemini-4-hydrogen"
    part = captured["contents"][0]
    assert isinstance(part, types.Part)
    assert part.inline_data is not None
    assert part.inline_data.data == sample_bytes
    assert part.inline_data.mime_type == "image/jpeg"
    assert captured["contents"][1] == "What text is shown?"


def test_gemini_fallback_model_on_transient_503(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-4-hydrogen")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "gemini-3.6-flash,gemini-3.5-flash-lite")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "10000")
    monkeypatch.setattr(gs.time, "sleep", lambda _secs: None)

    seen_models = []

    class FallbackModels:
        def generate_content(self, *, model, contents, config=None):
            seen_models.append(model)
            if model == "gemini-4-hydrogen":
                raise errors.APIError(
                    503,
                    {"error": {"code": 503, "message": "Overloaded", "status": "UNAVAILABLE"}},
                )
            return SimpleNamespace(text="OK from fallback")

    out = gs.generate_text(
        "Ping",
        max_retries=0,
        client=SimpleNamespace(models=FallbackModels()),
    )
    assert out == "OK from fallback"
    assert seen_models == ["gemini-4-hydrogen", "gemini-3.6-flash"]
