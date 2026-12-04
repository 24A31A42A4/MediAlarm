"""Medicine image registration, listing, and async in-memory extraction routes."""

import logging
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from backend.database import (
    LanguagePreference,
    ScanUploadResponse,
    UploadedImageResponse,
    delete_user_image_by_id,
    get_user,
    get_user_image_by_id,
    list_user_images,
    save_extracted_medicines_and_notifications,
    save_medicine_image_record,
    update_medicine_image_file_path,
)
from backend.database.db import normalize_phone_number
from backend.database.schemas import LocalImageRegisterRequest
from backend.services.auth_service import get_current_phone
from backend.services.gemini_service import GeminiServiceError
from backend.services.information_extraction import extract_medicines_from_images
from backend.services.supabase_storage import (
    delete_bytes,
    download_bytes,
    get_images_bucket,
    upload_bytes,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/images", tags=["images"])

_EXTRACTION_STATUS: dict[str, dict[str, object]] = {}


@router.post("/register", response_model=ScanUploadResponse, status_code=status.HTTP_201_CREATED)
def register_local_medicine_images(
    payload: LocalImageRegisterRequest,
    phone_number: str = Depends(get_current_phone),
) -> ScanUploadResponse:
    """Register client-stored image IDs in SQLite without saving files on backend disk."""
    if get_user(phone_number) is None:
        from backend.database.db import create_user
        from backend.database.schemas import RegistrationRequest

        create_user(RegistrationRequest(phone_number=phone_number))

    scan_id = uuid4().hex
    saved_records: list[UploadedImageResponse] = []
    for item in payload.items:
        record = save_medicine_image_record(
            scan_id=scan_id,
            phone_number=phone_number,
            file_path="local",
            source=item.source,
            mime_type=item.mime_type or "image/jpeg",
        )
        saved_records.append(record)
    return ScanUploadResponse(scan_id=scan_id, images=saved_records)


@router.get("", response_model=list[UploadedImageResponse])
def get_my_uploaded_images(
    phone_number: str = Depends(get_current_phone),
) -> list[UploadedImageResponse]:
    """List registered medicine image IDs and metadata for the authenticated user."""
    return list_user_images(phone_number)


def _image_extension_for_mime(mime_type: str) -> str:
    lowered = (mime_type or "").lower()
    if "png" in lowered:
        return ".png"
    if "webp" in lowered:
        return ".webp"
    return ".jpg"


@router.post("/{image_id}/content", response_model=UploadedImageResponse)
async def upload_my_image_content(
    image_id: int,
    file: UploadFile = File(...),
    phone_number: str = Depends(get_current_phone),
) -> UploadedImageResponse:
    """Upload raw image bytes to Supabase Storage and save the object key."""
    record = get_user_image_by_id(image_id, phone_number)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        )
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty image file",
        )
    mime = file.content_type or record.mime_type or "image/jpeg"
    ext = _image_extension_for_mime(mime)
    object_key = f"images/{normalize_phone_number(phone_number)}/{image_id}{ext}"
    uploaded = upload_bytes(get_images_bucket(), object_key, raw_bytes, content_type=mime)
    if uploaded:
        updated = update_medicine_image_file_path(image_id, phone_number, object_key)
        if updated is not None:
            return updated
    return record


@router.get("/{image_id}/content")
def download_my_image_content(
    image_id: int,
    phone_number: str = Depends(get_current_phone),
) -> Response:
    """Download medicine image bytes from Supabase Storage."""
    record = get_user_image_by_id(image_id, phone_number)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        )
    if not record.file_path or record.file_path == "local":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image content not in cloud storage",
        )
    data = download_bytes(get_images_bucket(), record.file_path)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image content not found in cloud storage",
        )
    return Response(content=data, media_type=record.mime_type or "image/jpeg")


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_uploaded_image(
    image_id: int,
    phone_number: str = Depends(get_current_phone),
) -> Response:
    """Delete a registered medicine image ID owned by the authenticated user."""
    record = delete_user_image_by_id(image_id, phone_number)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Image not found",
        )
    if record.file_path and record.file_path != "local":
        delete_bytes(get_images_bucket(), record.file_path)

    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _run_medicine_extraction_bg(
    phone_number: str,
    user: object,
    image_sources: list[tuple[bytes | str, str]],
    image_ids: list[int],
    resolved_language: LanguagePreference,
) -> None:
    """Run Gemini extraction in background and persist medicines to SQLite even if client disconnects."""
    try:
        image_inputs = []
        for source, mime_type in image_sources:
            data = download_bytes(get_images_bucket(), source) if isinstance(source, str) else source
            if not data:
                raise ValueError("Could not read a stored medicine photo")
            image_inputs.append((data, mime_type))
        result = extract_medicines_from_images(
            image_inputs,
            image_ids=image_ids,
            language=resolved_language,
            user_profile=user,
        )
        save_extracted_medicines_and_notifications(
            phone_number,
            result.medicines,
            language=resolved_language,
            user=user,
        )
        _EXTRACTION_STATUS[phone_number] = {
            "status": "done",
            "count": len(result.medicines),
            "error": None,
        }
    except GeminiServiceError as exc:
        logger.warning("Background Gemini extraction failed for %s: %s", phone_number, exc)
        _EXTRACTION_STATUS[phone_number] = {"status": "error", "count": 0, "error": str(exc)}
    except Exception as exc:
        logger.exception("Unexpected background extraction error for %s", phone_number)
        _EXTRACTION_STATUS[phone_number] = {"status": "error", "count": 0, "error": str(exc)}


@router.get("/extract-status")
def get_extraction_status(
    phone_number: str = Depends(get_current_phone),
) -> dict[str, object]:
    """Return background medicine extraction status for the authenticated user."""
    return _EXTRACTION_STATUS.get(phone_number, {"status": "idle", "count": 0, "error": None})


@router.post("/extract-local", status_code=status.HTTP_202_ACCEPTED)
async def extract_local_medicine_information(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] | None = File(default=None),
    image_ids: list[int] | None = Form(default=None),
    stored_image_ids: list[int] | None = Form(default=None),
    language: str | None = Form(default=None),
    phone_number: str = Depends(get_current_phone),
) -> JSONResponse:
    """Analyze cloud photos by ID and accept bytes for local photos."""
    files = files or []
    image_ids = image_ids or []
    stored_image_ids = stored_image_ids or []
    all_ids = image_ids + stored_image_ids
    if not all_ids or len(files) != len(image_ids) or len(set(all_ids)) != len(all_ids):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid image selection",
        )
    user = await run_in_threadpool(get_user, phone_number)
    if user is None:
        from backend.database.db import create_user
        from backend.database.schemas import RegistrationRequest

        user = await run_in_threadpool(create_user, RegistrationRequest(phone_number=phone_number))

    records = {
        record.id: record
        for record in await run_in_threadpool(list_user_images, phone_number)
    }
    if any(image_id not in records for image_id in all_ids):
        raise HTTPException(status_code=404, detail="Image not found")

    image_sources: list[tuple[bytes | str, str]] = []
    for upload, img_id in zip(files, image_ids):
        record = records[img_id]
        raw_bytes = await upload.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image file is empty",
            )
        image_sources.append((raw_bytes, upload.content_type or record.mime_type or "image/jpeg"))
    for image_id in stored_image_ids:
        record = records[image_id]
        if not record.file_path or record.file_path == "local":
            raise HTTPException(status_code=409, detail="Photo is only available locally")
        image_sources.append((record.file_path, record.mime_type or "image/jpeg"))

    try:
        resolved_language = (
            LanguagePreference(language.strip().lower())
            if language
            else (user.language_preference or LanguagePreference.ENGLISH)
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported language: {language}",
        ) from exc

    if _EXTRACTION_STATUS.get(phone_number, {}).get("status") == "processing":
        raise HTTPException(status_code=409, detail="Analysis already in progress")
    _EXTRACTION_STATUS[phone_number] = {"status": "processing", "count": 0, "error": None}
    background_tasks.add_task(
        _run_medicine_extraction_bg,
        phone_number,
        user,
        image_sources,
        all_ids,
        resolved_language,
    )
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"status": "processing", "medicines": []},
    )
