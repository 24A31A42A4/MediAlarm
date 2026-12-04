"""Async HTTP API client for MediDrishti AI backend."""

import asyncio
import os
from pathlib import Path
from typing import Any

import httpx
try:
    from dotenv import load_dotenv
except ImportError:  # Fallback inside mobile APK if python-dotenv is absent
    def load_dotenv(*_args: Any, **_kwargs: Any) -> bool:
        return False

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_API_BASE_URL = "https://medialaram-production.up.railway.app"


class ApiError(Exception):
    """Raised when the backend returns an error response or is unreachable."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def get_api_base_url() -> str:
    """Resolve the backend API base URL from .env / environment or default."""
    load_dotenv(PROJECT_ROOT / ".env", override=True)
    return (
        os.getenv("MEDIDRISHTI_API_URL")
        or os.getenv("API_BASE_URL")
        or DEFAULT_API_BASE_URL
    ).rstrip("/")


_HTTP_CLIENTS: dict[int, httpx.AsyncClient] = {}


def _get_http_client() -> httpx.AsyncClient:
    """Return a persistent keep-alive httpx.AsyncClient per running event loop."""
    loop_id = id(asyncio.get_running_loop())
    client = _HTTP_CLIENTS.get(loop_id)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )
        _HTTP_CLIENTS[loop_id] = client
    return client


async def _request_json(
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"{get_api_base_url()}{path}"
    try:
        client = _get_http_client()
        response = await client.request(
            method, url, json=json_body, headers=headers, timeout=timeout
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc

    if response.status_code >= 400:
        detail = response.text
        try:
            detail = response.json().get("detail", detail)
        except ValueError:
            pass
        raise ApiError(str(detail), status_code=response.status_code)

    return response.json()


async def issue_auth_token(phone_number: str) -> dict[str, Any]:
    """Exchange verified phone_number for a 24h JWT and registration status."""
    return await _request_json(
        "POST",
        "/auth/token",
        json_body={"phone_number": phone_number},
    )


async def fetch_auth_status(token: str) -> dict[str, Any]:
    """Verify stored JWT against /auth/me and return registration status."""
    return await _request_json("GET", "/auth/me", token=token)


async def complete_registration(
    token: str,
    *,
    phone_number: str,
    language_preference: str,
    full_name: str,
    age: int,
    gender: str,
    breakfast_time: str | None = None,
    lunch_time: str | None = None,
    dinner_time: str | None = None,
) -> dict[str, Any]:
    """Persist full user registration details with Bearer JWT authorization."""
    return await _request_json(
        "POST",
        "/registration",
        token=token,
        json_body={
            "phone_number": phone_number,
            "language_preference": language_preference,
            "full_name": full_name,
            "age": age,
            "gender": gender,
            "breakfast_time": breakfast_time,
            "lunch_time": lunch_time,
            "dinner_time": dinner_time,
        },
    )


async def register_local_images(
    token: str,
    photos: list[dict[str, Any]],
) -> dict[str, Any]:
    """Register locally stored photos in SQLite to obtain backend image IDs."""
    url = f"{get_api_base_url()}/images/register"
    headers = {"Authorization": f"Bearer {token}"}
    items = [
        {
            "source": str(p.get("source") or "gallery"),
            "mime_type": str(p.get("mime_type") or "image/jpeg"),
        }
        for p in photos
    ]
    try:
        client = _get_http_client()
        response = await client.post(
            url, headers=headers, json={"items": items}, timeout=15.0
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return dict(response.json())


async def upload_image_content(
    token: str,
    image_id: int,
    raw_bytes: bytes,
    mime_type: str = "image/jpeg",
) -> dict[str, Any]:
    """Upload raw image bytes to backend so they are persisted in Supabase Storage."""
    url = f"{get_api_base_url()}/images/{image_id}/content"
    headers = {"Authorization": f"Bearer {token}"}
    ext = "png" if "png" in mime_type.lower() else ("webp" if "webp" in mime_type.lower() else "jpg")
    files = {"file": (f"image_{image_id}.{ext}", raw_bytes, mime_type or "image/jpeg")}
    try:
        client = _get_http_client()
        response = await client.post(url, headers=headers, files=files, timeout=30.0)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return dict(response.json())


async def download_image_content(token: str, image_id: int) -> bytes | None:
    """Download raw image bytes from backend cloud storage, or None if unavailable."""
    url = f"{get_api_base_url()}/images/{image_id}/content"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.get(url, headers=headers, timeout=20.0)
    except httpx.HTTPError:
        return None
    if response.status_code == 200:
        return bytes(response.content)
    return None


async def fetch_extraction_status(token: str) -> dict[str, Any]:
    """Poll background medicine extraction status for the authenticated user."""
    return await _request_json("GET", "/images/extract-status", token=token)


async def fetch_registered_image_records(token: str) -> list[dict[str, Any]]:
    """Fetch image IDs and metadata from SQLite without downloading image files."""
    url = f"{get_api_base_url()}/images"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.get(url, headers=headers, timeout=15.0)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return list(response.json())


async def delete_uploaded_image(token: str, image_id: int) -> None:
    """Delete an uploaded medicine image owned by the authenticated user."""
    url = f"{get_api_base_url()}/images/{image_id}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.delete(url, headers=headers, timeout=10.0)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc

    if response.status_code >= 400:
        detail = response.text
        try:
            detail = response.json().get("detail", detail)
        except ValueError:
            pass
        raise ApiError(str(detail), status_code=response.status_code)


async def extract_local_medicine_information(
    token: str,
    photos: list[dict[str, Any]],
    *,
    language: str | None = None,
) -> dict[str, Any]:
    """Send cloud photo IDs and attach only local photo bytes."""
    url = f"{get_api_base_url()}/images/extract-local"
    headers = {"Authorization": f"Bearer {token}"}
    files_payload: list[tuple[str, tuple[str, bytes, str]]] = []
    image_id_values: list[str] = []
    stored_image_ids: list[str] = []
    for idx, photo in enumerate(photos):
        raw_bytes = photo.get("bytes")
        img_id = photo.get("id")
        if img_id is None:
            continue
        if photo.get("file_path") and photo["file_path"] != "local":
            stored_image_ids.append(str(int(img_id)))
            continue
        if not raw_bytes:
            raise ApiError("A local medicine photo is missing")
        mime_type = str(photo.get("mime_type") or "image/jpeg")
        files_payload.append(("files", (f"med_{idx}.jpg", raw_bytes, mime_type)))
        image_id_values.append(str(int(img_id)))
    if not image_id_values and not stored_image_ids:
        raise ApiError("No medicine photos selected")
    data_payload: dict[str, Any] = {
        "image_ids": image_id_values,
        "stored_image_ids": stored_image_ids,
    }
    if language is not None:
        data_payload["language"] = language

    try:
        client = _get_http_client()
        response = await client.post(
            url,
            headers=headers,
            files=files_payload,
            data=data_payload,
            timeout=120.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return dict(response.json())


async def fetch_extraction_status(token: str) -> dict[str, Any]:
    """Poll background medicine extraction status for the authenticated user."""
    return await _request_json("GET", "/images/extract-status", token=token)


async def fetch_today_notifications(token: str) -> dict[str, Any]:
    """Fetch today's scheduled notifications and not-taken medicines."""
    return await _request_json("GET", "/notifications/today", token=token)


async def fetch_saved_medicines(token: str) -> list[dict[str, Any]]:
    """Fetch persisted extracted medicines from SQLite without calling Gemini."""
    url = f"{get_api_base_url()}/notifications/medicines"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.get(url, headers=headers, timeout=10.0)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return response.json()


async def respond_to_notifications(
    token: str,
    notification_ids: list[int],
    status: str,
) -> list[dict[str, Any]]:
    """Mark one or more today's notifications as 'taken' or 'not_taken'."""
    url = f"{get_api_base_url()}/notifications/respond"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.post(
            url,
            headers=headers,
            json={"notification_ids": notification_ids, "status": status},
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return response.json()


async def snooze_notifications(
    token: str,
    notification_ids: list[int],
    scheduled_time: str,
) -> list[dict[str, Any]]:
    """Persist snoozed scheduled_time ONLY for today's notification IDs in SQLite."""
    url = f"{get_api_base_url()}/notifications/snooze"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.post(
            url,
            headers=headers,
            json={
                "notification_ids": notification_ids,
                "scheduled_time": scheduled_time,
            },
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    return list(response.json())


async def delete_saved_medicine(token: str, medicine_id: int) -> list[int]:
    """Delete a saved medicine, its notifications, and return linked voice IDs."""
    url = f"{get_api_base_url()}/notifications/medicines/{medicine_id}"
    headers = {"Authorization": f"Bearer {token}"}
    try:
        client = _get_http_client()
        response = await client.delete(url, headers=headers, timeout=15.0)
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    raw_ids = response.headers.get("X-Deleted-Voice-Ids", "")
    return [int(part) for part in raw_ids.split(",") if part.strip().isdigit()]


async def fetch_notification_voice_audio(
    token: str,
    notification_ids: Optional[list[int]] = None,
    *,
    medicine_id: Optional[int] = None,
    time_slot: Optional[str] = None,
    language: Optional[str] = None,
) -> tuple[bytes, int | None]:
    """Fetch raw WAV audio bytes and backend voice_id for notifications or a medicine."""
    url = f"{get_api_base_url()}/notifications/voice"
    headers = {"Authorization": f"Bearer {token}"}
    payload: dict[str, Any] = {}
    if notification_ids is not None:
        payload["notification_ids"] = notification_ids
    if medicine_id is not None:
        payload["medicine_id"] = medicine_id
    if time_slot is not None:
        payload["time_slot"] = time_slot
    if language is not None:
        payload["language"] = language
    try:
        client = _get_http_client()
        response = await client.post(
            url,
            headers=headers,
            json=payload,
            timeout=30.0,
        )
    except httpx.HTTPError as exc:
        raise ApiError(str(exc)) from exc
    if response.status_code >= 400:
        raise ApiError(response.text, status_code=response.status_code)
    raw_vid = response.headers.get("X-Voice-Id", "").strip()
    voice_id = int(raw_vid) if raw_vid.isdigit() else None
    return response.content, voice_id


async def fetch_monthly_analytics(
    token: str,
    *,
    month: Optional[str] = None,
) -> dict[str, Any]:
    """Fetch monthly and overall adherence analytics for the Dashboard tab."""
    path = f"/notifications/analytics?month={month}" if month else "/notifications/analytics"
    return await _request_json("GET", path, token=token)
