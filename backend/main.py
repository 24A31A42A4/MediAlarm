"""FastAPI backend entrypoint."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.database import init_db
from backend.database.db import resolve_database_url
from backend.routes import (
    auth_router,
    images_router,
    notifications_router,
    registration_router,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database schema (Supabase Postgres or SQLite) on backend startup."""
    init_db()
    yield


app = FastAPI(title="MediDrishti AI API", lifespan=lifespan)

_raw_origins = os.getenv("CORS_ORIGINS", "*").strip() or "*"
_allowed_origins = (
    ["*"]
    if _raw_origins == "*"
    else [o.strip() for o in _raw_origins.split(",") if o.strip()]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=_allowed_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Deployment health check reporting active database backend."""
    return {
        "status": "ok",
        "database": "postgres" if resolve_database_url() else "sqlite",
    }


app.include_router(auth_router)
app.include_router(images_router)
app.include_router(notifications_router)
app.include_router(registration_router)
