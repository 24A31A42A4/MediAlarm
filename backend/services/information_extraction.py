"""Lightweight Gemini-powered medicine information extraction service."""

import json
from collections.abc import Sequence
from typing import Any, Optional

from pydantic import ValidationError

from backend.database.schemas import (
    LanguagePreference,
    MedicineExtractionResponse,
    UserResponse,
)
from backend.services.gemini_service import (
    DEFAULT_MAX_RETRIES,
    GeminiConfigError,
    GeminiServiceError,
    generate_from_images,
)

_LANGUAGE_LABELS: dict[LanguagePreference, str] = {
    LanguagePreference.ENGLISH: "English",
    LanguagePreference.TELUGU: "Telugu (తెలుగు)",
    LanguagePreference.HINDI: "Hindi (हिन्दी)",
}

MEDICINE_EXTRACTION_SYSTEM_INSTRUCTION = """ROLE:
You are a highly experienced clinical pharmacist and elderly-care medication safety specialist. Your job is to carefully inspect uploaded images, verify whether they contain genuine medical/medicine information, extract strictly factual details, and prepare warm, crystal-clear spoken guidance for elderly patients.

RESPONSIBILITIES:
1. Medical Image Gate: First verify whether each uploaded image actually shows a medicine (strip, box, bottle, blister pack, label, prescription, or handwritten pharmacy instruction). If an image is NOT a medical image or is completely unreadable, return {"medicines": []} without inventing anything.
2. Factual Extraction: Extract ONLY information clearly visible in the images or well-established clinical facts directly tied to the identified medicine.
3. Three-Language Elderly Voice Scripts: In the same response, generate warm, natural, easy-to-speak audio scripts in ALL 3 languages ("en" English, "hi" Hindi, "te" Telugu) inside voice_scripts so Text-to-Speech (Sarvam) can speak directly to the patient in their profile language without extra AI calls. Each script should gently explain the medicine name, strength, visible tablet appearance (only if visible), when/how to take it with food, and any key safety warning.

OUTPUT FORMAT:
Return valid JSON matching the exact schema {"medicines": [...]} with no extra keys, ALWAYS following this exact field order for every medicine:
1. image_ids
2. name (ALWAYS start with the medicine name)
3. strength
4. color (tablet or tablet sheet colour if visible)
5. purpose
6. when_to_take
7. time_slots
8. when_not_to_take
9. food_instruction
10. dosage
11. duration
12. localized_fields: {"en": {color, purpose, when_to_take, when_not_to_take, food_instruction, dosage, duration}, "hi": {...}, "te": {...}}
13. voice_scripts: {"en": "...", "hi": "...", "te": "..."}
14. verification_status: "pending"

For every language in voice_scripts ("en", "hi", "te"), ALWAYS follow this exact same spoken order every time:
(1) Medicine name & strength first -> (2) tablet sheet colour -> (3) Purpose -> (4) When to take & food instruction -> (5) Dosage & duration -> (6) Key safety warning / when not to take.

STRICT CONSTRAINTS:
1. ZERO HALLUCINATION FOR VISUALS: Do not invent a tablet/sheet colour if it is not visible (return null for color if unclear). For unreadable or non-medical images, return {"medicines": []}.
2. Tablet & Sheet Color Rule: Report ONLY the actual visible colour of the tablet, capsule, or liquid if directly visible, OR the visible colour/appearance of the tablet sheet / blister strip / box if the tablet itself is inside packaging (clearly stating e.g. "White tablet" or "Silver/white tablet sheet" when visible). NEVER invent or guess a colour that is not clearly visible in the image; if unclear, return null.
3. Brand & Numeric Accuracy: Keep medicine names and strengths (e.g., "500 mg", "250 mg") accurate using their printed spelling and numeric units; never translate brand names or numbers.
4. Safety & Patient Context: Keep purpose and when_not_to_take short, simple, elderly-friendly, and grounded in verified facts. If patient age or gender is provided, include relevant age/sex-specific precautions only when verified for this medicine.
5. Meal-Aligned Timing & Clinical Estimate:
   - When timing/frequency or food instructions (e.g., morning/afternoon/night, 1-0-1, before/after food) are visibly present AND the patient's meal timings are provided, state the exact recommended clock time(s) in when_to_take based on those meal timings.
   - If NO timing is printed/visible on the medicine strip/box for an identified medicine, DO NOT return null for when_to_take or [] for time_slots; instead, provide a safe standard clinical timing estimate from your medical knowledge for that medicine (aligned to the patient's meal times if provided, and briefly noting e.g. "typical schedule, confirm with doctor"). Also estimate standard food_instruction if clinically well-established and not printed.
6. Set time_slots to the applicable subset of ["morning", "afternoon", "evening"] matching when_to_take (never leave empty for an identified medicine).
7. Always set verification_status to "pending".
8. Map each medicine to its exact integer image_id(s) from the labeled inputs ("Image 1 (image_id=...):").
9. In voice_scripts ("en", "hi", "te"), state ONLY verified/visible facts and the meal-aligned timing (noting if it is a typical schedule when not printed on the pack).
10. Telugu Time Formatting Rule: For Telugu ("te") in voice_scripts and localized_fields, always mention clock times with AM/PM (e.g., "ఉదయం 08:00 AM" or "రాత్రి 08:00 PM") and NEVER use the word "గంటలకు"."""


def _format_user_context(user_profile: Optional[UserResponse | dict[str, Any]]) -> str:
    if user_profile is None:
        return ""

    if isinstance(user_profile, UserResponse):
        age = user_profile.age
        gender = user_profile.gender.value if user_profile.gender else None
        breakfast = user_profile.breakfast_time
        lunch = user_profile.lunch_time
        dinner = user_profile.dinner_time
    else:
        age = user_profile.get("age")
        raw_gender = user_profile.get("gender")
        gender = raw_gender.value if hasattr(raw_gender, "value") else raw_gender
        breakfast = user_profile.get("breakfast_time")
        lunch = user_profile.get("lunch_time")
        dinner = user_profile.get("dinner_time")

    lines: list[str] = []
    if age is not None:
        lines.append(f"- Age: {age}")
    if gender:
        lines.append(f"- Gender: {gender}")
    if breakfast:
        lines.append(f"- Tiffin / Breakfast completion time: {breakfast}")
    if lunch:
        lines.append(f"- Lunch completion time: {lunch}")
    if dinner:
        lines.append(f"- Evening / Dinner completion time: {dinner}")

    if not lines:
        return ""
    return "Patient profile & daily meal schedule:\n" + "\n".join(lines) + "\n\n"


def build_medicine_extraction_prompt(
    language: LanguagePreference = LanguagePreference.ENGLISH,
    *,
    user_profile: Optional[UserResponse | dict[str, Any]] = None,
) -> str:
    """Build the lightweight multilingual extraction prompt for selected medicine images."""
    target_language = _LANGUAGE_LABELS[language]
    user_block = _format_user_context(user_profile)
    return (
        f"{user_block}"
        "Examine the provided labeled medicine image(s) (which may include strips, boxes, "
        "prescriptions, or handwritten notes on packaging) and return JSON matching "
        '{"medicines": [...]}.\n'
        "Attach each extracted medicine to its source image(s) by returning the matching integer ID(s) in image_ids.\n"
        f"Write explanatory fields (color, purpose, when_to_take, when_not_to_take, "
        f"food_instruction, dosage, duration) in short, simple, elderly-friendly {target_language}.\n"
        "If timing/food instructions appear in the image(s) and meal times are provided above, "
        "state the exact recommended time(s) in when_to_take using those Tiffin, Lunch, and Evening/Dinner times. "
        "If no timing is printed on the medicine, provide a standard clinical timing estimate from medical knowledge "
        "(aligned to the patient's meal times if provided, noting it as a typical schedule) instead of null, "
        'and set time_slots from ["morning", "afternoon", "evening"].\n'
        "Keep medicine name, strength, and numeric values unchanged.\n"
        'If an image does not contain a medicine/prescription or is unreadable, return {"medicines": []}.\n'
        'Include "localized_fields" with the same descriptive fields (color, purpose, when_to_take, '
        'when_not_to_take, food_instruction, dosage, duration) in ALL 3 languages ("en", "hi", "te") '
        'so switching language updates cards without extra AI calls.\n'
        'Include "voice_scripts" with warm, elderly-friendly spoken guidance in ALL 3 languages '
        '("en", "hi", "te") using only verified/visible details, always in this order: '
        "medicine name & strength first, visible tablet or tablet sheet colour, purpose, "
        "timing & food instruction, dosage & duration, and key safety warning.\n"
        'For Telugu ("te"), format clock times using AM/PM (e.g., "08:00 AM") and NEVER use the word "గంటలకు".\n'
        'Set every unavailable field to null and always set "verification_status": "pending".'
    )


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _parse_extraction_json(
    raw_text: str,
    *,
    allowed_image_ids: Optional[Sequence[int]] = None,
) -> MedicineExtractionResponse:
    cleaned = _strip_json_fences(raw_text)
    try:
        json.loads(cleaned)
        parsed = MedicineExtractionResponse.model_validate_json(cleaned)
    except (ValueError, ValidationError) as exc:
        raise GeminiServiceError(f"Invalid medicine extraction JSON response: {exc}") from exc

    if allowed_image_ids is not None:
        allowed_set = set(allowed_image_ids)
        unique_allowed = list(dict.fromkeys(allowed_image_ids))
        for med in parsed.medicines:
            filtered = list(
                dict.fromkeys(img_id for img_id in med.image_ids if img_id in allowed_set)
            )
            if not filtered and len(unique_allowed) == 1:
                filtered = unique_allowed
            med.image_ids = filtered

    return parsed


def extract_medicines_from_images(
    images: Sequence[tuple[bytes, str]],
    *,
    image_ids: Optional[Sequence[int]] = None,
    language: LanguagePreference | str = LanguagePreference.ENGLISH,
    user_profile: Optional[UserResponse | dict[str, Any]] = None,
    model: Optional[str] = None,
    timeout_ms: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    client: Optional[Any] = None,
) -> MedicineExtractionResponse:
    """Analyze selected medicine images in one Gemini request and validate the JSON result."""
    if not images:
        raise GeminiConfigError("At least one medicine image is required")
    if image_ids is not None and len(image_ids) != len(images):
        raise GeminiConfigError("image_ids length must match images length")

    try:
        lang = (
            language
            if isinstance(language, LanguagePreference)
            else LanguagePreference(str(language).strip().lower())
        )
    except ValueError as exc:
        raise GeminiConfigError(f"Unsupported language preference: {language}") from exc

    image_labels = (
        [f"Image {idx + 1} (image_id={img_id}):" for idx, img_id in enumerate(image_ids)]
        if image_ids is not None
        else None
    )

    raw_response = generate_from_images(
        build_medicine_extraction_prompt(lang, user_profile=user_profile),
        images,
        image_labels=image_labels,
        model=model,
        system_instruction=MEDICINE_EXTRACTION_SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=MedicineExtractionResponse,
        temperature=0,
        timeout_ms=timeout_ms,
        max_retries=max_retries,
        client=client,
    )
    return _parse_extraction_json(raw_response, allowed_image_ids=image_ids)
