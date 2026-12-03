"""Tests for MediDrishti AI backend registration schema, persistence, and routes."""

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app


def test_supported_languages(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        response = client.get("/registration/languages")

    assert response.status_code == 200
    assert response.json() == [
        {"code": "en", "name": "English"},
        {"code": "hi", "name": "Hindi"},
        {"code": "te", "name": "Telugu"},
    ]


def test_register_phone_only_then_update_profile(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        phone_resp = client.post(
            "/registration",
            json={"phone_number": "+91 9876543210"},
        )
        assert phone_resp.status_code == 201
        created = phone_resp.json()
        assert created["phone_number"] == "9876543210"
        assert created["language_preference"] is None
        assert created["full_name"] is None
        assert created["age"] is None
        assert created["gender"] is None
        assert created["created_at"]

        update_resp = client.post(
            "/registration",
            json={
                "phone_number": "9876543210",
                "language_preference": "te",
                "full_name": "  Rama Rao  ",
                "age": 62,
                "gender": "Male",
                "breakfast_time": "8:30 AM",
                "lunch_time": "13:15",
                "dinner_time": "8:00 pm",
            },
        )
        assert update_resp.status_code == 201
        updated = update_resp.json()
        assert updated["phone_number"] == "9876543210"
        assert updated["language_preference"] == "te"
        assert updated["full_name"] == "Rama Rao"
        assert updated["age"] == 62
        assert updated["gender"] == "male"
        assert updated["breakfast_time"] == "08:30 AM"
        assert updated["lunch_time"] == "01:15 PM"
        assert updated["dinner_time"] == "08:00 PM"

        get_resp = client.get("/registration/users/9876543210")
        assert get_resp.status_code == 200
        assert get_resp.json() == updated

        list_resp = client.get("/registration/users")
        assert list_resp.status_code == 200
        assert list_resp.json() == [updated]


def test_reject_invalid_inputs_and_missing_phone(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        for bad_payload in (
            {"phone_number": "12345"},
            {"phone_number": "9876543210", "language_preference": "fr"},
            {"phone_number": "9876543210", "full_name": "   "},
            {"phone_number": "9876543210", "age": -1},
            {"phone_number": "9876543210", "gender": "other"},
            {"phone_number": "9876543210", "gender": "unknown"},
            {"phone_number": "9876543210", "breakfast_time": "25:99"},
        ):
            bad_resp = client.post("/registration", json=bad_payload)
            assert bad_resp.status_code == 422

        missing_resp = client.get("/registration/users/9999999999")
        assert missing_resp.status_code == 404
        bad_phone_get = client.get("/registration/users/123")
        assert bad_phone_get.status_code == 422
