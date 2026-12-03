"""Tests for Phase 3 lightweight medicine information extraction."""

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from google.genai import types
from PIL import Image, ImageDraw

from backend.database.schemas import LanguagePreference, MedicineExtractionResponse
from backend.main import app
from backend.services import information_extraction as ie


def _make_sample_jpeg(label: str = "SAMPLE", bg=(255, 255, 255)) -> bytes:
    img = Image.new("RGB", (480, 200), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, 464, 184], outline=(20, 20, 20), width=3)
    draw.text((36, 75), label, fill=(20, 20, 20), font_size=28)
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def test_schema_normalizes_missing_values_and_forces_pending() -> None:
    parsed = MedicineExtractionResponse.model_validate(
        {
            "medicines": [
                {
                    "name": "Example Medicine",
                    "strength": "500 mg",
                    "color": "N/A",
                    "purpose": "   ",
                    "when_to_take": "null",
                    "when_not_to_take": None,
                    "food_instruction": "unknown",
                    "dosage": "",
                    "duration": "NA",
                    "verification_status": "verified",
                }
            ]
        }
    )
    med = parsed.medicines[0]
    assert med.name == "Example Medicine"
    assert med.strength == "500 mg"
    assert med.color is None
    assert med.purpose is None
    assert med.when_to_take is None
    assert med.when_not_to_take is None
    assert med.food_instruction is None
    assert med.dosage is None
    assert med.duration is None
    assert med.verification_status == "pending"


def test_single_multi_handwritten_color_and_unreadable_scenarios(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.6-flash")
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "10000")

    calls = []

    def _make_mock_client(payload: dict):
        class FakeModels:
            def generate_content(self, *, model, contents, config=None):
                calls.append({"model": model, "contents": contents, "config": config})
                return SimpleNamespace(text=json.dumps(payload, ensure_ascii=False))

        return SimpleNamespace(models=FakeModels())

    # 1. Single image with visible tablet colour + missing dosage/timing (auto-links single image_id)
    img_visible = _make_sample_jpeg("Medicine A 500 mg")
    res_single = ie.extract_medicines_from_images(
        [(img_visible, "image/jpeg")],
        image_ids=[101],
        language=LanguagePreference.ENGLISH,
        client=_make_mock_client(
            {
                "medicines": [
                    {
                        "name": "Medicine A",
                        "strength": "500 mg",
                        "color": "White",
                        "purpose": "Used to reduce fever and mild pain.",
                        "when_to_take": None,
                        "when_not_to_take": "Avoid if allergic or with severe liver issues.",
                        "food_instruction": None,
                        "dosage": None,
                        "duration": None,
                        "verification_status": "pending",
                    }
                ]
            }
        ),
    )
    assert len(res_single.medicines) == 1
    assert res_single.medicines[0].image_ids == [101]
    assert res_single.medicines[0].color == "White"
    assert res_single.medicines[0].dosage is None
    assert res_single.medicines[0].when_to_take is None
    assert res_single.medicines[0].verification_status == "pending"
    assert calls[-1]["contents"][0] == "Image 1 (image_id=101):"
    assert isinstance(calls[-1]["contents"][1], types.Part)
    assert calls[-1]["config"].response_mime_type == "application/json"

    # 2. Multiple images (box + handwritten instructions, no visible tablet colour) in 1 API call
    #    Verifies per-image labeling, user_profile meal timings, and filtering out invalid/hallucinated image_ids (999)
    img_box = _make_sample_jpeg("Box 650 mg")
    img_hand = _make_sample_jpeg("1-0-1 After Food 3 Days")
    calls_before = len(calls)
    res_multi = ie.extract_medicines_from_images(
        [(img_box, "image/jpeg"), (img_hand, "image/jpeg")],
        image_ids=[201, 202],
        language="en",
        user_profile={
            "full_name": "Private Name",
            "phone_number": "9133755914",
            "age": 65,
            "gender": "female",
            "breakfast_time": "08:30 AM",
            "lunch_time": "01:30 PM",
            "dinner_time": "08:00 PM",
        },
        client=_make_mock_client(
            {
                "medicines": [
                    {
                        "image_ids": [201, 999, 202, 201],
                        "name": "Sample Tablet",
                        "strength": "650 mg",
                        "color": None,
                        "purpose": "Used for fever and headache relief.",
                        "when_to_take": "Morning and night",
                        "when_not_to_take": "Do not exceed daily recommended dose.",
                        "food_instruction": "After food",
                        "dosage": "1 tablet twice daily",
                        "duration": "3 days",
                        "verification_status": "pending",
                    }
                ]
            }
        ),
    )
    assert len(calls) == calls_before + 1
    assert calls[-1]["contents"][0] == "Image 1 (image_id=201):"
    assert isinstance(calls[-1]["contents"][1], types.Part)
    assert calls[-1]["contents"][2] == "Image 2 (image_id=202):"
    assert isinstance(calls[-1]["contents"][3], types.Part)
    prompt_sent = calls[-1]["contents"][4]
    assert "Age: 65" in prompt_sent
    assert "Gender: female" in prompt_sent
    assert "08:30 AM" in prompt_sent and "01:30 PM" in prompt_sent and "08:00 PM" in prompt_sent
    assert "Private Name" not in prompt_sent and "9133755914" not in prompt_sent
    assert res_multi.medicines[0].image_ids == [201, 202]
    assert res_multi.medicines[0].color is None
    assert res_multi.medicines[0].food_instruction == "After food"
    assert res_multi.medicines[0].duration == "3 days"

    # 3. Unreadable image returns empty medicines list without guessing
    res_unreadable = ie.extract_medicines_from_images(
        [(_make_sample_jpeg("", bg=(180, 180, 180)), "image/jpeg")],
        language=LanguagePreference.ENGLISH,
        client=_make_mock_client({"medicines": []}),
    )
    assert res_unreadable.medicines == []


def test_multilingual_prompts_and_extract_route_by_image_ids(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(tmp_path / "extract.db"))
    monkeypatch.setenv("MEDIDRISHTI_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-bytes-long")

    seen_calls = []

    def _fake_generate(
        images,
        *,
        image_ids=None,
        language=LanguagePreference.ENGLISH,
        user_profile=None,
        **_kwargs,
    ):
        seen_calls.append((len(images), list(image_ids or []), language, user_profile))
        lang = (
            language
            if isinstance(language, LanguagePreference)
            else LanguagePreference(language)
        )
        returned_ids = list(image_ids or [])
        if lang == LanguagePreference.TELUGU:
            return MedicineExtractionResponse.model_validate(
                {
                    "medicines": [
                        {
                            "image_ids": returned_ids,
                            "name": "Dolo-650",
                            "strength": "650 mg",
                            "color": None,
                            "purpose": "జ్వరం మరియు నొప్పిని తగ్గించడానికి ఉపయోగిస్తారు.",
                            "when_to_take": "ఉదయం మరియు రాత్రి",
                            "when_not_to_take": "కాలేయ సమస్యలు ఉంటే వైద్యుడిని సంప్రదించండి.",
                            "food_instruction": "భోజనం తర్వాత",
                            "dosage": "1 టాబ్లెట్",
                            "duration": "3 రోజులు",
                            "verification_status": "pending",
                        }
                    ]
                }
            )
        if lang == LanguagePreference.HINDI:
            return MedicineExtractionResponse.model_validate(
                {
                    "medicines": [
                        {
                            "image_ids": returned_ids,
                            "name": "Dolo-650",
                            "strength": "650 mg",
                            "color": None,
                            "purpose": "बुखार और दर्द कम करने के लिए उपयोग किया जाता है।",
                            "when_to_take": "सुबह और रात",
                            "when_not_to_take": "लिवर की समस्या हो तो डॉक्टर से पूछें।",
                            "food_instruction": "खाना खाने के बाद",
                            "dosage": "1 गोली",
                            "duration": "3 दिन",
                            "verification_status": "pending",
                        }
                    ]
                }
            )
        return MedicineExtractionResponse.model_validate(
            {
                "medicines": [
                    {
                        "image_ids": returned_ids,
                        "name": "Dolo-650",
                        "strength": "650 mg",
                        "color": None,
                        "purpose": "Used for fever and pain relief.",
                        "when_to_take": None,
                        "when_not_to_take": None,
                        "food_instruction": None,
                        "dosage": None,
                        "duration": None,
                        "verification_status": "pending",
                    }
                ]
            }
        )

    from backend.routes import images as images_route

    monkeypatch.setattr(images_route, "extract_medicines_from_images", _fake_generate)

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
                "dinner_time": "08:00 PM",
            },
        )

        upload_resp = client.post(
            "/images/register",
            headers=headers,
            json={
                "items": [
                    {"source": "camera", "mime_type": "image/jpeg"},
                    {"source": "gallery", "mime_type": "image/jpeg"},
                ]
            },
        )
        assert upload_resp.status_code == 201
        uploaded = upload_resp.json()
        img_ids = [item["id"] for item in uploaded["images"]]
        jpeg_1 = _make_sample_jpeg("Dolo-650 650 mg")
        jpeg_2 = _make_sample_jpeg("1-0-1 After Food")

        # Unauthenticated rejected
        assert (
            client.post(
                "/images/extract-local",
                files=[("files", ("strip.jpg", jpeg_1, "image/jpeg"))],
                data={"image_ids": [str(img_ids[0])]},
            ).status_code
            == 401
        )
        # Missing/mismatched files vs image_ids rejected
        assert client.post("/images/extract-local", headers=headers).status_code == 422

        # Cross-user ID rejected with 404
        other_tok = client.post("/auth/token", json={"phone_number": "9999999999"}).json()[
            "access_token"
        ]
        assert (
            client.post(
                "/images/extract-local",
                headers={"Authorization": f"Bearer {other_tok}"},
                files=[("files", ("strip.jpg", jpeg_1, "image/jpeg"))],
                data={"image_ids": [str(img_ids[0])]},
            ).status_code
            == 404
        )

        # User's saved language_preference ("te") used automatically
        te_resp = client.post(
            "/images/extract-local",
            headers=headers,
            files=[
                ("files", ("strip.jpg", jpeg_1, "image/jpeg")),
                ("files", ("note.jpg", jpeg_2, "image/jpeg")),
            ],
            data={"image_ids": [str(i) for i in img_ids]},
        )
        assert te_resp.status_code == 202
        assert client.get("/images/extract-status", headers=headers).json()["status"] == "done"
        te_saved = client.get("/notifications/medicines", headers=headers).json()
        assert te_saved[0]["image_ids"] == img_ids
        assert te_saved[0]["name"] == "Dolo-650"
        assert te_saved[0]["strength"] == "650 mg"
        assert te_saved[0]["verification_status"] == "pending"
        assert seen_calls[-1][:3] == (2, img_ids, LanguagePreference.TELUGU)
        passed_profile = seen_calls[-1][3]
        assert passed_profile.age == 62 and passed_profile.gender.value == "male"
        assert passed_profile.breakfast_time == "08:30 AM"
        assert passed_profile.lunch_time == "01:30 PM"
        assert passed_profile.dinner_time == "08:00 PM"

        # Hindi ("hi") explicit language override
        hi_resp = client.post(
            "/images/extract-local",
            headers=headers,
            files=[
                ("files", ("strip.jpg", jpeg_1, "image/jpeg")),
                ("files", ("note.jpg", jpeg_2, "image/jpeg")),
            ],
            data={"image_ids": [str(i) for i in img_ids], "language": "hi"},
        )
        assert hi_resp.status_code == 202
        hi_saved = client.get("/notifications/medicines", headers=headers).json()
        assert hi_saved[0]["image_ids"] == img_ids
        assert hi_saved[0]["name"] == "Dolo-650"
        assert hi_saved[0]["strength"] == "650 mg"
        assert seen_calls[-1][:3] == (2, img_ids, LanguagePreference.HINDI)

        # English ("en") single image ID
        en_resp = client.post(
            "/images/extract-local",
            headers=headers,
            files=[("files", ("strip.jpg", jpeg_1, "image/jpeg"))],
            data={"image_ids": [str(img_ids[0])], "language": "en"},
        )
        assert en_resp.status_code == 202
        en_saved = client.get("/notifications/medicines", headers=headers).json()
        assert en_saved[0]["image_ids"] == [img_ids[0]]
        assert seen_calls[-1][:3] == (1, [img_ids[0]], LanguagePreference.ENGLISH)


def test_medical_prompt_tablet_sheet_color_and_three_language_voice_routing(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify medical prompt rules (tablet/sheet color, non-medical gate, 3-lang voice_scripts) via pytest."""
    from fastapi.testclient import TestClient

    from backend.database.db import init_db
    from backend.main import app
    from backend.routes import images as images_route
    from backend.routes import notifications as notifications_route
    from backend.services import information_extraction as ie

    # 1. Verify structured medical prompt sections & tablet/sheet colour rule
    instr = ie.MEDICINE_EXTRACTION_SYSTEM_INSTRUCTION
    for required_section in (
        "ROLE:",
        "RESPONSIBILITIES:",
        "OUTPUT FORMAT:",
        "STRICT CONSTRAINTS:",
        "ZERO HALLUCINATION",
        "tablet sheet",
        "voice_scripts",
    ):
        assert required_section in instr

    db_path = tmp_path / "prompt_voice.db"
    upload_dir = tmp_path / "uploads"
    init_db(db_path)
    monkeypatch.setenv("MEDIDRISHTI_DB_PATH", str(db_path))
    monkeypatch.setenv("MEDIDRISHTI_UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MEDIDRISHTI_VOICE_DIR", str(tmp_path / "voice"))

    # 2. Non-medical image returns empty medicines without hallucination
    def _fake_non_medical(*_args, **_kwargs):
        return '{"medicines": []}'

    monkeypatch.setattr(ie, "generate_from_images", _fake_non_medical)
    non_med = ie.extract_medicines_from_images(
        [(99, _make_sample_jpeg("random cat photo"), "image/jpeg")],
        language=LanguagePreference.ENGLISH,
    )
    assert non_med.medicines == []

    # 3. Valid medicine image extracts tablet/sheet color + 3-language voice_scripts and routes to Sarvam
    def _fake_extract_with_voice(images, **_kwargs):
        return MedicineExtractionResponse.model_validate(
            {
                "medicines": [
                    {
                        "image_ids": list(_kwargs.get("image_ids") or []),
                        "name": "Terjox-250",
                        "strength": "250 mg",
                        "color": "Silver and white tablet sheet",
                        "purpose": "Treats fungal skin infections.",
                        "when_to_take": "Morning 08:30 AM and Night 08:30 PM",
                        "time_slots": ["morning", "evening"],
                        "food_instruction": "After food",
                        "dosage": "1 tablet",
                        "duration": "10 days",
                        "voice_scripts": {
                            "en": "Pick the silver and white Terjox-250 tablet sheet. Take 1 tablet after food.",
                            "hi": "चांदी और सफेद रंग की Terjox-250 टैबलेट शीट लें। भोजन के बाद 1 गोली लें।",
                            "te": "వెండి మరియు తెలుపు రంగు Terjox-250 టాబ్లెట్ షీట్ తీసుకోండి. భోజనం తర్వాత 1 టాబ్లెట్ వేసుకోండి.",
                        },
                        "verification_status": "pending",
                    }
                ]
            }
        )

    spoken_calls: list[tuple[str, LanguagePreference]] = []

    def _fake_sarvam(text: str, *, language=LanguagePreference.ENGLISH, **_kwargs) -> bytes:
        spoken_calls.append((text, language))
        return b"RIFF\x24\x00\x00\x00WAVEfmt "

    monkeypatch.setattr(images_route, "extract_medicines_from_images", _fake_extract_with_voice)
    monkeypatch.setattr(notifications_route, "synthesize_speech", _fake_sarvam)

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
                "full_name": "Lakshmi",
                "age": 66,
                "gender": "female",
                "breakfast_time": "08:30 AM",
                "dinner_time": "08:30 PM",
            },
        )
        up = client.post(
            "/images/register",
            headers=headers,
            json={"items": [{"source": "camera", "mime_type": "image/jpeg"}]},
        )
        img_id = up.json()["images"][0]["id"]
        ext = client.post(
            "/images/extract-local",
            headers=headers,
            files=[("files", ("sheet.jpg", _make_sample_jpeg("Terjox-250"), "image/jpeg"))],
            data={"image_ids": [str(img_id)]},
        )
        assert ext.status_code == 202
        saved_meds = client.get("/notifications/medicines", headers=headers).json()
        assert saved_meds[0]["color"] == "Silver and white tablet sheet"

        med_id = saved_meds[0]["id"]
        voice_te = client.post(
            "/notifications/voice",
            headers=headers,
            json={"medicine_id": med_id, "time_slot": "morning"},
        )
        assert voice_te.status_code == 200
        assert "వెండి మరియు తెలుపు రంగు Terjox-250" in spoken_calls[-1][0]
        assert "ఉదయం 08:30 AM" in spoken_calls[-1][0]
        assert spoken_calls[-1][1] == LanguagePreference.TELUGU

        voice_hi = client.post(
            "/notifications/voice",
            headers=headers,
            json={"medicine_id": med_id, "time_slot": "evening", "language": "hi"},
        )
        assert voice_hi.status_code == 200
        assert "चांदी और सफेद रंग की Terjox-250" in spoken_calls[-1][0]
        assert spoken_calls[-1][1] == LanguagePreference.HINDI
