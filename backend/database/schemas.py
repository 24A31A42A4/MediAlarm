"""Pydantic schemas for MediDrishti AI user registration."""

import re
from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class LanguagePreference(str, Enum):
    """Supported user languages (English, Hindi, and Telugu)."""

    ENGLISH = "en"
    HINDI = "hi"
    TELUGU = "te"


class Gender(str, Enum):
    """Supported gender options for registration."""

    MALE = "male"
    FEMALE = "female"


class LanguageOption(BaseModel):
    """Metadata describing a supported language option."""

    code: LanguagePreference
    name: str


SUPPORTED_LANGUAGES: tuple[LanguageOption, ...] = (
    LanguageOption(code=LanguagePreference.ENGLISH, name="English"),
    LanguageOption(code=LanguagePreference.HINDI, name="Hindi"),
    LanguageOption(code=LanguagePreference.TELUGU, name="Telugu"),
)


def normalize_phone_number(value: object) -> str:
    """Normalize a phone number input to 10 digits (accepting optional +91 prefix)."""
    if not isinstance(value, str):
        raise ValueError("phone_number must be a string")
    digits = re.sub(r"[\s\-()]+", "", value.strip())
    if digits.startswith("+91"):
        digits = digits[3:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not re.fullmatch(r"\d{10}", digits):
        raise ValueError("phone_number must be a valid 10-digit mobile number")
    return digits


def normalize_meal_time(value: object) -> Optional[str]:
    """Normalize optional meal time ('08:30', '8:30 AM', '13:15') to 'HH:MM AM/PM'."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("meal time must be a string")
    cleaned = re.sub(r"\s+", " ", value.strip().upper())
    if not cleaned:
        return None
    for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return parsed.strftime("%I:%M %p")
        except ValueError:
            continue
    raise ValueError("meal time must be formatted like '08:30 AM' or '13:30'")


class RegistrationRequest(BaseModel):
    """Registration payload keyed by phone_number."""

    phone_number: str = Field(..., min_length=10, max_length=16)
    language_preference: Optional[LanguagePreference] = None
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    age: Optional[int] = Field(default=None, ge=0, le=150)
    gender: Optional[Gender] = None
    breakfast_time: Optional[str] = Field(default=None, max_length=16)
    lunch_time: Optional[str] = Field(default=None, max_length=16)
    dinner_time: Optional[str] = Field(default=None, max_length=16)

    @field_validator("phone_number", mode="before")
    @classmethod
    def _validate_phone_number(cls, value: object) -> str:
        return normalize_phone_number(value)

    @field_validator("full_name", mode="before")
    @classmethod
    def _strip_full_name(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("full_name must not be blank")
            return stripped
        return value

    @field_validator("gender", mode="before")
    @classmethod
    def _normalize_gender(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("breakfast_time", "lunch_time", "dinner_time", mode="before")
    @classmethod
    def _validate_meal_times(cls, value: object) -> Optional[str]:
        return normalize_meal_time(value)


class UserResponse(BaseModel):
    """Registered user record keyed by phone_number."""

    phone_number: str
    language_preference: Optional[LanguagePreference] = None
    full_name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[Gender] = None
    breakfast_time: Optional[str] = None
    lunch_time: Optional[str] = None
    dinner_time: Optional[str] = None
    created_at: str


class AuthTokenRequest(BaseModel):
    """Payload to issue a 24h JWT after frontend POC OTP verification."""

    phone_number: str = Field(..., min_length=10, max_length=16)

    @field_validator("phone_number", mode="before")
    @classmethod
    def _validate_phone_number(cls, value: object) -> str:
        return normalize_phone_number(value)


class AuthTokenResponse(BaseModel):
    """JWT token response with registration completion status."""

    access_token: str
    token_type: str = "bearer"
    expires_in_hours: int
    phone_number: str
    is_registered: bool
    user: Optional[UserResponse] = None


class AuthStatusResponse(BaseModel):
    """Current authenticated user and registration status."""

    phone_number: str
    is_registered: bool
    user: Optional[UserResponse] = None


class ImageSource(str, Enum):
    """Origin of an uploaded medicine image."""

    CAMERA = "camera"
    GALLERY = "gallery"


class LocalImageRegisterItem(BaseModel):
    """Metadata for a photo stored in client-side app user storage."""

    source: ImageSource = ImageSource.GALLERY
    mime_type: str = "image/jpeg"


class LocalImageRegisterRequest(BaseModel):
    """Request registering client-stored images in SQLite to obtain image IDs."""

    items: list[LocalImageRegisterItem] = Field(..., min_length=1)


class UploadedImageResponse(BaseModel):
    """Persisted medicine image metadata linked to a user."""

    id: int
    scan_id: str
    phone_number: str
    file_path: str
    source: ImageSource
    mime_type: str
    created_at: str


class ScanUploadResponse(BaseModel):
    """Batch upload response grouping saved medicine images under scan_id."""

    scan_id: str
    images: list[UploadedImageResponse]


def _normalize_optional_text(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.lower() in {"null", "none", "n/a", "na", "unknown"}:
            return None
        return stripped
    return value


class LocalizedMedicineFields(BaseModel):
    """Localized descriptive medicine fields for one language."""

    color: Optional[str] = None
    purpose: Optional[str] = None
    when_to_take: Optional[str] = None
    when_not_to_take: Optional[str] = None
    food_instruction: Optional[str] = None
    dosage: Optional[str] = None
    duration: Optional[str] = None

    @field_validator(
        "color",
        "purpose",
        "when_to_take",
        "when_not_to_take",
        "food_instruction",
        "dosage",
        "duration",
        mode="before",
    )
    @classmethod
    def _clean_localized_fields(cls, value: object) -> object:
        return _normalize_optional_text(value)


class LocalizedMedicineTranslations(BaseModel):
    """Pre-generated descriptive medicine fields in all 3 supported languages."""

    en: Optional[LocalizedMedicineFields] = None
    hi: Optional[LocalizedMedicineFields] = None
    te: Optional[LocalizedMedicineFields] = None


class VoiceScripts(BaseModel):
    """Pre-generated elderly-friendly spoken voice scripts in all 3 supported languages."""

    en: Optional[str] = None
    hi: Optional[str] = None
    te: Optional[str] = None

    @field_validator("en", "hi", "te", mode="before")
    @classmethod
    def _clean_scripts(cls, value: object) -> object:
        return _normalize_optional_text(value)


class MedicineInfo(BaseModel):
    """Lightweight extracted information for a single medicine."""

    image_ids: list[int] = Field(default_factory=list)
    name: Optional[str] = None
    strength: Optional[str] = None
    color: Optional[str] = None
    purpose: Optional[str] = None
    when_to_take: Optional[str] = None
    time_slots: list[Literal["morning", "afternoon", "evening"]] = Field(
        default_factory=list
    )
    when_not_to_take: Optional[str] = None
    food_instruction: Optional[str] = None
    dosage: Optional[str] = None
    duration: Optional[str] = None
    localized_fields: LocalizedMedicineTranslations = Field(
        default_factory=LocalizedMedicineTranslations
    )
    voice_scripts: VoiceScripts = Field(default_factory=VoiceScripts)
    verification_status: Literal["pending"] = "pending"

    @field_validator(
        "name",
        "strength",
        "color",
        "purpose",
        "when_to_take",
        "when_not_to_take",
        "food_instruction",
        "dosage",
        "duration",
        mode="before",
    )
    @classmethod
    def _clean_optional_fields(cls, value: object) -> object:
        return _normalize_optional_text(value)

    @field_validator("verification_status", mode="before")
    @classmethod
    def _enforce_pending_status(cls, _value: object) -> Literal["pending"]:
        return "pending"


class MedicineExtractionResponse(BaseModel):
    """Lightweight structured medicine extraction payload."""

    medicines: list[MedicineInfo] = Field(default_factory=list)


class MedicineExtractionRequest(BaseModel):
    """Request identifying uploaded user images (by image IDs or scan_id) to analyze."""

    image_ids: Optional[list[int]] = None
    scan_id: Optional[str] = None
    language: Optional[LanguagePreference] = None


NotificationStatus = Literal["pending", "taken", "not_taken"]


class SavedMedicineRecord(MedicineInfo):
    """Persisted medicine record stored after Gemini extraction."""

    id: int
    phone_number: str
    language: LanguagePreference = LanguagePreference.ENGLISH
    duration_days: int = 10
    created_at: str


class NotificationRecord(BaseModel):
    """Daily scheduled medication notification entry stored in SQLite."""

    id: int
    phone_number: str
    medicine_id: int
    medicine_name: Optional[str] = None
    strength: Optional[str] = None
    color: Optional[str] = None
    food_instruction: Optional[str] = None
    dosage: Optional[str] = None
    image_ids: list[int] = Field(default_factory=list)
    scheduled_date: str
    time_slot: str
    scheduled_time: str
    status: NotificationStatus = "pending"
    responded_at: Optional[str] = None
    created_at: str


class TodayNotificationsResponse(BaseModel):
    """Today's notifications and not-taken medicines for the Home screen."""

    date: str
    notifications: list[NotificationRecord] = Field(default_factory=list)
    not_taken_today: list[NotificationRecord] = Field(default_factory=list)


class NotificationRespondRequest(BaseModel):
    """User confirmation payload marking notifications taken or not_taken."""

    notification_ids: list[int] = Field(..., min_length=1)
    status: Literal["taken", "not_taken"]


class NotificationSnoozeRequest(BaseModel):
    """Payload updating scheduled_time in DB when a reminder is snoozed."""

    notification_ids: list[int] = Field(..., min_length=1)
    scheduled_time: str = Field(..., min_length=1)


class NotificationVoiceRequest(BaseModel):
    """Payload requesting Sarvam TTS audio for due notifications or a saved medicine."""

    notification_ids: Optional[list[int]] = None
    medicine_id: Optional[int] = None
    time_slot: Optional[Literal["morning", "afternoon", "evening", "unscheduled"]] = None
    language: Optional[LanguagePreference] = None


class MedicineAdherenceItem(BaseModel):
    """Per-medicine adherence breakdown for a month."""

    medicine_id: int
    medicine_name: str
    strength: Optional[str] = None
    taken: int = 0
    not_taken: int = 0
    pending: int = 0
    total: int = 0
    adherence_pct: int = 0


class DailyAdherenceItem(BaseModel):
    """Daily adherence summary within the requested month."""

    date: str
    taken: int = 0
    not_taken: int = 0
    pending: int = 0
    total: int = 0


class MonthlyAnalyticsResponse(BaseModel):
    """Monthly and all-time adherence analytics for the Dashboard tab."""

    month: str
    total_scheduled: int = 0
    taken_count: int = 0
    not_taken_count: int = 0
    pending_count: int = 0
    adherence_pct: int = 0
    ever_total: int = 0
    ever_taken: int = 0
    ever_not_taken: int = 0
    ever_adherence_pct: int = 0
    by_medicine: list[MedicineAdherenceItem] = Field(default_factory=list)
    by_day: list[DailyAdherenceItem] = Field(default_factory=list)
