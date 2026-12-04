"""Daily medication notification and Sarvam TTS voice routes."""

import hashlib
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status

from backend.database import (
    LanguagePreference,
    MonthlyAnalyticsResponse,
    NotificationRecord,
    NotificationRespondRequest,
    NotificationSnoozeRequest,
    NotificationVoiceRequest,
    SavedMedicineRecord,
    TodayNotificationsResponse,
    get_monthly_analytics,
    get_today_notifications,
    get_user,
    list_saved_medicines,
    register_voice_record,
    update_notifications_status,
)
from backend.database.db import (
    delete_saved_medicine,
    get_voice_record_by_cache_key,
    list_voice_file_paths_for_medicine,
    normalize_phone_number,
    snooze_notifications,
)
from backend.services.auth_service import get_current_phone
from backend.services.supabase_storage import (
    delete_bytes,
    download_bytes,
    get_voices_bucket,
    upload_bytes,
)
from backend.services.voice_service import (
    SarvamConfigError,
    SarvamRateLimitError,
    SarvamServiceError,
    SarvamTimeoutError,
    synthesize_speech,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


def build_notification_voice_script(
    items: list[NotificationRecord],
    language: LanguagePreference,
) -> str:
    """Build an elderly-friendly spoken reminder script for the selected medicines."""
    med_parts: list[str] = []
    for item in items:
        desc_bits: list[str] = [item.medicine_name or "medicine"]
        if item.strength:
            desc_bits.append(item.strength)
        if item.color:
            desc_bits.append(item.color)
        if item.dosage:
            desc_bits.append(item.dosage)
        if item.food_instruction:
            desc_bits.append(item.food_instruction)
        med_parts.append(", ".join(desc_bits))

    joined = "; ".join(med_parts)
    if language == LanguagePreference.TELUGU:
        return (
            f"ఇప్పుడు మీ మందులు వేసుకునే సమయం అయింది. {joined}. "
            "దయచేసి మందు వేసుకొని, వేసుకున్నాను లేదా వేసుకోలేదు అని నిర్ధారించండి."
        )
    if language == LanguagePreference.HINDI:
        return (
            f"अब आपकी दवाई लेने का समय हो गया है। {joined}। "
            "कृपया दवाई लें और बताएं कि आपने दवाई ले ली या नहीं ली।"
        )
    return (
        f"It is time to take your medicine. {joined}. "
        "Please take it and confirm Taken or Not Taken."
    )


_SLOT_VOICE_LABELS: dict[LanguagePreference, dict[str, str]] = {
    LanguagePreference.ENGLISH: {
        "morning": "Morning",
        "afternoon": "Afternoon",
        "evening": "Evening / Night",
    },
    LanguagePreference.HINDI: {
        "morning": "सुबह",
        "afternoon": "दोपहर",
        "evening": "शाम / रात",
    },
    LanguagePreference.TELUGU: {
        "morning": "ఉదయం",
        "afternoon": "మధ్యాహ్నం",
        "evening": "సాయంత్రం / రాత్రి",
    },
}


def build_single_medicine_voice_script(
    med: SavedMedicineRecord,
    language: LanguagePreference,
    *,
    time_slot: Optional[str] = None,
    scheduled_time: Optional[str] = None,
) -> str:
    """Build an elderly-friendly spoken summary for one medicine (optionally slot-specific)."""
    slot_label = _SLOT_VOICE_LABELS.get(language, {}).get(time_slot or "")
    slot_prefix = (
        f"{slot_label} {scheduled_time}".strip() if scheduled_time else slot_label
    ) if slot_label else None

    pregenerated = getattr(getattr(med, "voice_scripts", None), language.value, None)
    if pregenerated:
        if slot_prefix:
            return f"{slot_prefix}. {pregenerated}"
        return pregenerated

    bits: list[str] = [med.name or "medicine"]
    if med.strength:
        bits.append(med.strength)
    if med.color:
        bits.append(med.color)
    if med.purpose:
        bits.append(med.purpose)
    if slot_prefix:
        bits.append(slot_prefix)
    elif med.when_to_take:
        bits.append(med.when_to_take)
    if med.food_instruction:
        bits.append(med.food_instruction)
    if med.dosage:
        bits.append(med.dosage)
    if med.duration:
        bits.append(med.duration)
    return ". ".join(bits) + "."


@router.get("/today", response_model=TodayNotificationsResponse)
def get_my_today_notifications(
    phone_number: str = Depends(get_current_phone),
) -> TodayNotificationsResponse:
    """Return today's scheduled notifications and missed (not_taken) medicines."""
    return get_today_notifications(phone_number)


@router.get("/analytics", response_model=MonthlyAnalyticsResponse)
def get_my_monthly_analytics(
    month: Optional[str] = None,
    phone_number: str = Depends(get_current_phone),
) -> MonthlyAnalyticsResponse:
    """Return monthly and overall adherence analytics for the Dashboard tab."""
    return get_monthly_analytics(phone_number, month=month)


@router.get("/medicines", response_model=list[SavedMedicineRecord])
def get_my_saved_medicines(
    phone_number: str = Depends(get_current_phone),
) -> list[SavedMedicineRecord]:
    """Return persisted extracted medicines from SQLite without calling Gemini."""
    return list_saved_medicines(phone_number)


@router.delete("/medicines/{medicine_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_saved_medicine(
    medicine_id: int,
    phone_number: str = Depends(get_current_phone),
) -> Response:
    """Delete a saved medicine, its scheduled notifications, and its linked voice IDs."""
    voice_paths = list_voice_file_paths_for_medicine(medicine_id)
    deleted, voice_ids = delete_saved_medicine(phone_number, medicine_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Medicine not found",
        )
    voices_bucket = get_voices_bucket()
    for vp in voice_paths:
        if vp and vp != "local":
            delete_bytes(voices_bucket, vp)
    headers = (
        {"X-Deleted-Voice-Ids": ",".join(str(vid) for vid in voice_ids)}
        if voice_ids
        else None
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT, headers=headers)


@router.post("/respond", response_model=list[NotificationRecord])
def respond_to_my_notifications(
    payload: NotificationRespondRequest,
    phone_number: str = Depends(get_current_phone),
) -> list[NotificationRecord]:
    """Mark one or more today's notifications as taken or not_taken."""
    updated = update_notifications_status(
        phone_number,
        payload.notification_ids,
        payload.status,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notifications not found",
        )
    return updated


@router.post("/snooze", response_model=list[NotificationRecord])
def snooze_my_notifications(
    payload: NotificationSnoozeRequest,
    phone_number: str = Depends(get_current_phone),
) -> list[NotificationRecord]:
    """Update scheduled_time in SQLite ONLY for today's snoozed notification(s)."""
    updated = snooze_notifications(
        phone_number,
        payload.notification_ids,
        payload.scheduled_time,
    )
    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notifications not found",
        )
    return updated


@router.post("/voice")
def generate_notification_voice(
    payload: NotificationVoiceRequest,
    phone_number: str = Depends(get_current_phone),
) -> Response:
    """Synthesize cached Sarvam TTS WAV audio for notification_ids or a medicine_id."""
    if not payload.notification_ids and payload.medicine_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide notification_ids or medicine_id",
        )

    user = get_user(phone_number)
    language = (
        payload.language
        or (user.language_preference if user and user.language_preference else None)
        or LanguagePreference.ENGLISH
    )

    if payload.medicine_id is not None:
        med = next(
            (m for m in list_saved_medicines(phone_number) if m.id == payload.medicine_id),
            None,
        )
        if med is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Medicine not found",
            )
        slot_times = {
            "morning": user.breakfast_time if user else None,
            "afternoon": user.lunch_time if user else None,
            "evening": user.dinner_time if user else None,
        }
        script = build_single_medicine_voice_script(
            med,
            language,
            time_slot=payload.time_slot,
            scheduled_time=slot_times.get(payload.time_slot or ""),
        )
    else:
        today = get_today_notifications(phone_number)
        wanted = set(payload.notification_ids or [])
        matched = [item for item in today.notifications if item.id in wanted]
        if not matched:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notifications not found",
            )
        script = build_notification_voice_script(matched, language)

    cache_key = hashlib.sha256(f"{script}|{language.value}".encode("utf-8")).hexdigest()
    voices_bucket = get_voices_bucket()
    existing = get_voice_record_by_cache_key(cache_key, language.value)
    if existing is not None:
        existing_id, existing_path = existing
        if existing_path and existing_path != "local":
            cached_audio = download_bytes(voices_bucket, existing_path)
            if cached_audio:
                return Response(
                    content=cached_audio,
                    media_type="audio/wav",
                    headers={"X-Voice-Id": str(existing_id)},
                )

    try:
        audio_bytes = synthesize_speech(
            script,
            language=language,
            medicine_id=payload.medicine_id,
        )
    except SarvamConfigError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except SarvamRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except SarvamTimeoutError as exc:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc)) from exc
    except SarvamServiceError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    voice_id = register_voice_record(
        cache_key,
        language.value,
        mime_type="audio/wav",
        medicine_id=payload.medicine_id,
    )
    object_key = f"voices/{normalize_phone_number(phone_number)}/{voice_id}.wav"
    if upload_bytes(voices_bucket, object_key, audio_bytes, content_type="audio/wav"):
        register_voice_record(
            cache_key,
            language.value,
            mime_type="audio/wav",
            medicine_id=payload.medicine_id,
            file_path=object_key,
        )
    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={"X-Voice-Id": str(voice_id)},
    )
