"""JWT generation and verification service configured from .env."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

_bearer_scheme = HTTPBearer(auto_error=False)


def get_jwt_settings() -> tuple[str, str, int]:
    """Read JWT secret, algorithm, and expiration hours from environment."""
    load_dotenv(PROJECT_ROOT / ".env")
    secret = (os.getenv("JWT_SECRET_KEY") or os.getenv("SUPABASE_JWT_SECRET") or "").strip()
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY (or SUPABASE_JWT_SECRET) is not configured in .env")
    algorithm = os.getenv("JWT_ALGORITHM", "HS256").strip() or "HS256"
    expire_hours = int(os.getenv("JWT_EXPIRE_HOURS", "24"))
    return secret, algorithm, expire_hours


def create_access_token(phone_number: str) -> tuple[str, int]:
    """Create a signed JWT access token for phone_number valid for JWT_EXPIRE_HOURS."""
    secret, algorithm, expire_hours = get_jwt_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(hours=expire_hours)
    payload = {
        "sub": phone_number,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=algorithm)
    return token, expire_hours


def decode_access_token(token: str) -> str:
    """Validate a JWT access token and return the subject phone_number."""
    secret, algorithm, _ = get_jwt_settings()
    try:
        payload = jwt.decode(token, secret, algorithms=[algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject missing",
        )
    return subject


def get_current_phone(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> str:
    """FastAPI dependency requiring a valid Bearer JWT and returning phone_number."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization Bearer token required",
        )
    return decode_access_token(credentials.credentials)


def get_optional_phone(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> Optional[str]:
    """FastAPI dependency validating Bearer JWT when provided, or returning None."""
    if credentials is None:
        return None
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization scheme",
        )
    return decode_access_token(credentials.credentials)
