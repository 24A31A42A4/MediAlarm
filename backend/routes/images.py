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

from backend.database import (
    LanguagePreference,
    ScanUploadResponse,
    UploadedImageResponse,
    clear_user_medicines_and_notifications,
    delete_user_image_by_id,
    get_user,
    get_user_image_by_id,
    list_user_images,
    save_extracted_medicines_and_notifications,
    save_medicine_image_record,
)
from backend.database.schemas import LocalImageRegisterRequest
from backend.services.auth_service import get_current_phone
from backend.services.gemini_service import GeminiServiceError
from backend.services.information_extraction import extract_medicines_from_images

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

    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _run_medicine_extraction_bg(
    phone_number: str,
    user: object,
    image_inputs: list[tuple[bytes, str]],
    image_ids: list[int],
    resolved_language: LanguagePreference,
) -> None:
    """Run Gemini extraction in background and persist medicines to SQLite even if client disconnects."""
    try:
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
    files: list[UploadFile] = File(...),
    image_ids: list[int] = Form(...),
    language: str | None = Form(default=None),
    phone_number: str = Depends(get_current_phone),
) -> JSONResponse:
    """Clear prior user medicines/notifications and run Gemini extraction asynchronously."""
    if not files or len(files) != len(image_ids):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="files and image_ids must be non-empty and equal length",
        )
    user = get_user(phone_number)
    if user is None:
        from backend.database.db import create_user
        from backend.database.schemas import RegistrationRequest

        user = create_user(RegistrationRequest(phone_number=phone_number))

    image_inputs: list[tuple[bytes, str]] = []
    for upload, img_id in zip(files, image_ids):
        record = get_user_image_by_id(int(img_id), phone_number)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Image not found",
            )
        raw_bytes = await upload.read()
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image file is empty",
            )
        image_inputs.append((raw_bytes, upload.content_type or record.mime_type or "image/jpeg"))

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

    # Clear old notifications/medicines for this phone before triggering Gemini
    clear_user_medicines_and_notifications(phone_number)
    _EXTRACTION_STATUS[phone_number] = {"status": "processing", "count": 0, "error": None}
    background_tasks.add_task(
        _run_medicine_extraction_bg,
        phone_number,
        user,
        image_inputs,
        [int(i) for i in image_ids],
        resolved_language,
    )
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={"status": "processing", "medicines": []},
    )
