"""Registration API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status

from backend.database import (
    SUPPORTED_LANGUAGES,
    LanguageOption,
    RegistrationRequest,
    UserResponse,
    create_user,
    get_user,
    list_users,
)
from backend.services.auth_service import get_optional_phone

router = APIRouter(prefix="/registration", tags=["registration"])


@router.get("/languages", response_model=list[LanguageOption])
def get_supported_languages() -> list[LanguageOption]:
    """Return supported registration languages (English, Hindi, and Telugu)."""
    return list(SUPPORTED_LANGUAGES)


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegistrationRequest,
    auth_phone: Optional[str] = Depends(get_optional_phone),
) -> UserResponse:
    """Create or update a user keyed by phone_number."""
    if auth_phone is not None and auth_phone != payload.phone_number:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token phone_number does not match registration phone_number",
        )
    return create_user(payload)


@router.get("/users", response_model=list[UserResponse])
def get_registered_users() -> list[UserResponse]:
    """List all registered users."""
    return list_users()


@router.get("/users/{phone_number}", response_model=UserResponse)
def get_registered_user(phone_number: str) -> UserResponse:
    """Fetch a registered user by phone_number."""
    try:
        user = get_user(phone_number)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user
