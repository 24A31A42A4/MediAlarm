"""Authentication routes issuing and validating 24h JWT tokens."""

from fastapi import APIRouter, Depends

from backend.database import (
    AuthStatusResponse,
    AuthTokenRequest,
    AuthTokenResponse,
    get_user,
    is_registration_complete,
)
from backend.services.auth_service import create_access_token, get_current_phone

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", response_model=AuthTokenResponse)
def issue_token(payload: AuthTokenRequest) -> AuthTokenResponse:
    """Issue a 24h JWT for a verified phone number and report registration status."""
    token, expire_hours = create_access_token(payload.phone_number)
    user = get_user(payload.phone_number)
    return AuthTokenResponse(
        access_token=token,
        expires_in_hours=expire_hours,
        phone_number=payload.phone_number,
        is_registered=is_registration_complete(user),
        user=user,
    )


@router.get("/me", response_model=AuthStatusResponse)
def get_auth_status(phone_number: str = Depends(get_current_phone)) -> AuthStatusResponse:
    """Validate Bearer JWT and return current user and registration status."""
    user = get_user(phone_number)
    return AuthStatusResponse(
        phone_number=phone_number,
        is_registered=is_registration_complete(user),
        user=user,
    )
