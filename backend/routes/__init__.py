"""API route definitions."""

from backend.routes.auth import router as auth_router
from backend.routes.images import router as images_router
from backend.routes.notifications import router as notifications_router
from backend.routes.registration import router as registration_router

__all__ = [
    "auth_router",
    "images_router",
    "notifications_router",
    "registration_router",
]
