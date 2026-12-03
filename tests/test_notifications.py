"""End-to-end tests for daily medication notifications, Taken/Not-Taken tracking, and Sarvam voice."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from backend.database.db import parse_duration_days
from backend.database.schemas import LanguagePreference, MedicineExtractionResponse
from backend.main import app


def _make_jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (200, 200), (125, 44, 204)).save(buf, format="JPEG")
    return buf.getvalue()


def test_parse_duration_days_defaults_to_10() -> None:
    assert parse_duration_days(None) == 10
    assert parse_duration_days("") == 10
    assert parse_duration_days("3 days") == 3
    assert parse_duration_days("10 రోజులు") == 10
    assert parse_duration_days("2 weeks") == 14
    assert parse_duration_days("1 month") == 30


def test_extract_auto_schedules_10_days_and_taken_not_taken_flow(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "notif.db"))
    monkeypatch.setenv("MEDIDRISHTI_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")

    from backend.routes import images as images_route
    from backend.routes import notifications as notif_route

    def _fake_extract(images, *, image_ids=None, language=LanguagePreference.ENGLISH, **_kw):
        return MedicineExtractionResponse.model_validate(
            {
                "medicines": [
                    {
                        "image_ids": list(image_ids or []),
                        "name": "Terjox-250",
                        "strength": "250 mg",
                        "color": "White",
                        "purpose": "ఫంగల్ ఇన్ఫెక్షన్ల చికిత్స కోసం",
                        "when_to_take": "ఉదయం 08:30 AM మరియు రాత్రి 08:30 PM",
                        "time_slots": ["morning", "evening"],
                        "food_instruction": "భోజనం తర్వాత",
                        "dosage": "1 టాబ్లెట్",
                        "duration": None,
                        "verification_status": "pending",
                    }
                ]
            }
        )

    spoken_scripts = []

    def _fake_tts(text: str, *, language=LanguagePreference.ENGLISH, **_kw) -> bytes:
        spoken_scripts.append((text, language))
        return b"RIFF\x24\x00\x00\x00WAVEfmt "

    monkeypatch.setattr(images_route, "extract_medicines_from_images", _fake_extract)
    monkeypatch.setattr(notif_route, "synthesize_speech", _fake_tts)

    with TestClient(app) as client:
        tok = client.post("/auth/token", json={"phone_number": "9133755914"}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {tok}"}

        client.post(
            "/registration",
            headers=headers,
            json={
                "phone_number": "9133755914",
                "language_preference": "te",
                "full_name": "Ravi",
                "age": 62,
                "gender": "male",
                "breakfast_time": "08:30 AM",
                "lunch_time": "01:30 PM",
                "dinner_time": "08:30 PM",
            },
        )

        up = client.post(
            "/images/register",
            headers=headers,
            json={"items": [{"source": "camera", "mime_type": "image/jpeg"}]},
        )
        assert up.status_code == 201
        img_id = up.json()["images"][0]["id"]

        # Extract once -> async background extraction saves medicine to DB (notification scheduling paused)
        ext = client.post(
            "/images/extract-local",
            headers=headers,
            files=[("files", ("med.jpg", _make_jpeg_bytes(), "image/jpeg"))],
            data={"image_ids": [str(img_id)]},
        )
        assert ext.status_code == 202

        saved = client.get("/notifications/medicines", headers=headers)
        assert saved.status_code == 200
        assert len(saved.json()) == 1
        med_id = saved.json()[0]["id"]
        assert saved.json()[0]["duration_days"] == 10

        today = client.get("/notifications/today", headers=headers)
        assert today.status_code == 200
        today_body = today.json()
        assert len(today_body["notifications"]) == 2
        assert today_body["not_taken_today"] == []
        morning_id = today_body["notifications"][0]["id"]
        assert today_body["notifications"][0]["scheduled_time"] == "08:30 AM"

        # Today-only Snooze updates ONLY today's row; tomorrow's row stays at 08:30 AM
        snooze_resp = client.post(
            "/notifications/snooze",
            headers=headers,
            json={"notification_ids": [morning_id], "scheduled_time": "08:33 AM"},
        )
        assert snooze_resp.status_code == 200
        assert snooze_resp.json()[0]["scheduled_time"] == "08:33 AM"
        assert snooze_resp.json()[0]["status"] == "pending"

        import sqlite3
        conn = sqlite3.connect(tmp_path / "notif.db")
        try:
            future_rows = conn.execute(
                "SELECT scheduled_time FROM notifications WHERE medicine_id = ? AND id != ? AND time_slot = 'morning'",
                (med_id, morning_id),
            ).fetchall()
        finally:
            conn.close()
        assert len(future_rows) == 9
        assert all(row[0] == "08:30 AM" for row in future_rows)

        # Mark morning notification as NOT TAKEN -> appears in not_taken_today
        r_not = client.post(
            "/notifications/respond",
            headers=headers,
            json={"notification_ids": [morning_id], "status": "not_taken"},
        )
        assert r_not.status_code == 200
        assert r_not.json()[0]["status"] == "not_taken"
        assert len(client.get("/notifications/today", headers=headers).json()["not_taken_today"]) == 1

        # Mark morning notification as TAKEN -> clears not_taken_today
        r_taken = client.post(
            "/notifications/respond",
            headers=headers,
            json={"notification_ids": [morning_id], "status": "taken"},
        )
        assert r_taken.status_code == 200
        assert client.get("/notifications/today", headers=headers).json()["not_taken_today"] == []

        # Per-medicine Listen endpoint supports slot-specific scripts + language override
        med_voice_resp = client.post(
            "/notifications/voice",
            headers=headers,
            json={"medicine_id": med_id, "time_slot": "morning", "language": "te"},
        )
        assert med_voice_resp.status_code == 200
        assert med_voice_resp.headers["content-type"] == "audio/wav"
        assert med_voice_resp.content.startswith(b"RIFF")
        assert "Terjox-250" in spoken_scripts[-1][0]
        assert "ఉదయం 08:30 AM" in spoken_scripts[-1][0]
        assert spoken_scripts[-1][1] == LanguagePreference.TELUGU

        med_evening_resp = client.post(
            "/notifications/voice",
            headers=headers,
            json={"medicine_id": med_id, "time_slot": "evening", "language": "te"},
        )
        assert med_evening_resp.status_code == 200
        assert "సాయంత్రం / రాత్రి 08:30 PM" in spoken_scripts[-1][0]
        assert spoken_scripts[-1][0] != spoken_scripts[-2][0]

        # Auth & cross-user protection
        assert client.get("/notifications/today").status_code == 401
        other_tok = client.post("/auth/token", json={"phone_number": "9999999999"}).json()[
            "access_token"
        ]
        other_headers = {"Authorization": f"Bearer {other_tok}"}
        assert (
            client.post(
                "/notifications/voice",
                headers=other_headers,
                json={"medicine_id": med_id},
            ).status_code
            == 404
        )
        assert (
            client.delete(
                f"/notifications/medicines/{med_id}",
                headers=other_headers,
            ).status_code
            == 404
        )

        # Verify X-Voice-Id was returned and delete medicine -> removes DB voice IDs too
        assert med_voice_resp.headers.get("X-Voice-Id")
        del_resp = client.delete(f"/notifications/medicines/{med_id}", headers=headers)
        assert del_resp.status_code == 204
        assert del_resp.headers.get("X-Deleted-Voice-Ids")
        assert client.get("/notifications/medicines", headers=headers).json() == []
