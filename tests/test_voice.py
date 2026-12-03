"""Offline unit tests for Sarvam AI voice service setup (zero live credit burn)."""

import binascii
from pathlib import Path
from types import SimpleNamespace

import httpx
from sarvamai.core.api_error import ApiError as SarvamSdkApiError

from backend.database.db import init_db
from backend.services import voice_service as vs


def test_sarvam_config_and_input_validation(monkeypatch) -> None:
    monkeypatch.setenv("SARVAM_API_KEY", "")
    try:
        vs.get_sarvam_settings()
        raise AssertionError("Expected SarvamConfigError for empty SARVAM_API_KEY")
    except vs.SarvamConfigError:
        pass

    monkeypatch.setenv("SARVAM_API_KEY", "test-sarvam-key")
    monkeypatch.setenv("SARVAM_TIMEOUT_MS", "abc")
    try:
        vs.get_sarvam_settings()
        raise AssertionError("Expected SarvamConfigError for invalid timeout")
    except vs.SarvamConfigError:
        pass

    monkeypatch.setenv("SARVAM_TIMEOUT_MS", "25000")
    key, model, timeout_ms = vs.get_sarvam_settings()
    assert key == "test-sarvam-key"
    assert model
    assert timeout_ms == 25000

    try:
        vs.synthesize_speech("   ")
        raise AssertionError("Expected SarvamConfigError for blank text")
    except vs.SarvamConfigError:
        pass

    try:
        vs.synthesize_speech("x" * (vs.MAX_TTS_CHARACTERS + 1))
        raise AssertionError("Expected SarvamConfigError for oversized text")
    except vs.SarvamConfigError:
        pass

    try:
        vs.resolve_sarvam_language("fr")
        raise AssertionError("Expected SarvamConfigError for unsupported language")
    except vs.SarvamConfigError:
        pass


def test_sarvam_tts_languages_and_raw_audio_bytes(tmp_path: Path, monkeypatch) -> None:
    import sqlite3

    db_path = tmp_path / "tts_cache.db"
    init_db(db_path)
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(db_path))
    monkeypatch.setenv("SARVAM_API_KEY", "test-sarvam-key")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TIMEOUT_MS", "15000")
    vs._TTS_AUDIO_CACHE.clear()

    calls = []
    expected_by_bcp47 = {
        "en-IN": b"RIFF\x24\x00\x00\x00WAVEfmt-en",
        "hi-IN": b"RIFF\x24\x00\x00\x00WAVEfmt-hi",
        "te-IN": b"RIFF\x24\x00\x00\x00WAVEfmt-te",
    }

    class FakeTTS:
        def convert(self, **kwargs):
            calls.append(kwargs)
            payload = expected_by_bcp47[kwargs["language_code"]]
            encoded_chunk = binascii.b2a_base64(payload, newline=False).decode("ascii")
            return SimpleNamespace(audios=[encoded_chunk])

    fake_client = SimpleNamespace(text_to_speech=FakeTTS())

    for lang_code, expected_bcp47 in (("en", "en-IN"), ("hi", "hi-IN"), ("te", "te-IN")):
        audio = vs.synthesize_speech(
            "Take one pill.",
            language=lang_code,
            client=fake_client,
        )
        assert audio == expected_by_bcp47[expected_bcp47]
        assert calls[-1]["language_code"] == expected_bcp47
        assert calls[-1]["model"] == "bulbul:v4-flash"
        assert calls[-1]["enable_cached_responses"] is True

    # Verify SQLite stores ID + file_path='local' only (no audio_blob, no backend disk files)
    conn = sqlite3.connect(db_path)
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(tts_audio_cache)").fetchall()}
        assert "file_path" in cols
        assert "audio_blob" not in cols
        rows = conn.execute(
            "SELECT id, language, file_path FROM tts_audio_cache ORDER BY language"
        ).fetchall()
    finally:
        conn.close()
    assert [r[1] for r in rows] == ["en", "hi", "te"]
    assert all(r[2] == "local" for r in rows)

    # Repeat identical request -> served from memory cache without extra SDK call
    calls_before_cached = len(calls)
    cached_audio = vs.synthesize_speech(
        "Take one pill.",
        language="en",
        client=fake_client,
    )
    assert cached_audio == expected_by_bcp47["en-IN"]
    assert len(calls) == calls_before_cached


def test_sarvam_rate_limit_timeout_and_non_retryable_errors(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "rate_limit.db"
    init_db(db_path)
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(db_path))
    monkeypatch.setenv("MEDIDRISHTI_VOICE_DIR", str(tmp_path / "voice"))
    monkeypatch.setenv("SARVAM_API_KEY", "test-sarvam-key")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TIMEOUT_MS", "10000")
    monkeypatch.setattr(vs.time, "sleep", lambda _secs: None)
    vs._TTS_AUDIO_CACHE.clear()

    attempts = {"count": 0}
    expected_wav = b"RIFFWAVE"
    encoded_chunk = binascii.b2a_base64(expected_wav, newline=False).decode("ascii")

    class Flaky429TTS:
        def convert(self, **_kwargs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                raise SarvamSdkApiError(status_code=429, body={"message": "Rate limit"})
            return SimpleNamespace(audios=[encoded_chunk])

    out = vs.synthesize_speech(
        "Take medicine.",
        max_retries=1,
        client=SimpleNamespace(text_to_speech=Flaky429TTS()),
    )
    assert out == expected_wav
    assert attempts["count"] == 2

    class Exhausted429TTS:
        def convert(self, **_kwargs):
            raise SarvamSdkApiError(status_code=429, body={"message": "Quota exceeded"})

    try:
        vs.synthesize_speech(
            "Take medicine.",
            use_cache=False,
            max_retries=1,
            client=SimpleNamespace(text_to_speech=Exhausted429TTS()),
        )
        raise AssertionError("Expected SarvamRateLimitError")
    except vs.SarvamRateLimitError as exc:
        assert exc.status_code == 429

    class TimeoutTTS:
        def convert(self, **_kwargs):
            raise httpx.ReadTimeout("timed out")

    try:
        vs.synthesize_speech(
            "Take medicine.",
            use_cache=False,
            max_retries=1,
            client=SimpleNamespace(text_to_speech=TimeoutTTS()),
        )
        raise AssertionError("Expected SarvamTimeoutError")
    except vs.SarvamTimeoutError:
        pass

    forbidden_calls = {"count": 0}

    class ForbiddenTTS:
        def convert(self, **_kwargs):
            forbidden_calls["count"] += 1
            raise SarvamSdkApiError(status_code=403, body={"message": "Invalid key"})

    try:
        vs.synthesize_speech(
            "Take medicine.",
            use_cache=False,
            max_retries=2,
            client=SimpleNamespace(text_to_speech=ForbiddenTTS()),
        )
        raise AssertionError("Expected SarvamServiceError on 403")
    except vs.SarvamServiceError as exc:
        assert exc.status_code == 403
        assert forbidden_calls["count"] == 1


def test_local_voice_storage_and_cleanup(tmp_path: Path) -> None:
    from frontend.services.local_voice import (
        delete_local_voices_for_medicine,
        load_local_voice,
        load_local_voice_by_key,
        save_local_voice,
    )

    wav = b"RIFF\x24\x00\x00\x00WAVEfmt-local"
    saved = save_local_voice(
        "9133755914",
        42,
        wav,
        lookup_key="med:7:morning:te",
        medicine_id=7,
        base_dir=tmp_path,
    )
    assert saved.is_file()
    assert saved.name == "42.wav"
    assert load_local_voice("9133755914", 42, base_dir=tmp_path) == wav
    assert load_local_voice_by_key("9133755914", "med:7:morning:te", base_dir=tmp_path) == wav

    removed = delete_local_voices_for_medicine("9133755914", 7, base_dir=tmp_path)
    assert removed == 1
    assert not saved.exists()
    assert load_local_voice_by_key("9133755914", "med:7:morning:te", base_dir=tmp_path) is None
