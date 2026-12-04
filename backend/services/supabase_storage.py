"""Supabase S3-compatible object storage helper for MediDrishti AI.

Stores medicine images and synthesized TTS voice WAV files in private
Supabase Storage buckets via the S3 protocol. When S3 environment
variables are not configured (e.g. offline unit tests), operations
gracefully no-op so local SQLite/cache workflows keep working.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

logger = logging.getLogger(__name__)


def get_images_bucket() -> str:
    """Return the configured Supabase Storage bucket name for medicine images."""
    return (
        os.getenv("SUPABASE_IMAGES_BUCKET")
        or os.getenv("SUPABASE_STORAGE_BUCKET")
        or "medicine-images"
    ).strip() or "medicine-images"


def get_voices_bucket() -> str:
    """Return the configured Supabase Storage bucket name for voice audio files."""
    return (
        os.getenv("SUPABASE_VOICES_BUCKET")
        or os.getenv("SUPABASE_STORAGE_BUCKET")
        or "medicine-voices"
    ).strip() or "medicine-voices"


def is_storage_configured() -> bool:
    """Return True when Supabase S3 credentials and endpoint are configured."""
    return bool(
        (os.getenv("S3_ENDPOINT") or "").strip()
        and (os.getenv("S3_ACCESS_KEY_ID") or "").strip()
        and (os.getenv("S3_SECRET_ACCESS_KEY") or "").strip()
    )


@lru_cache(maxsize=1)
def _get_s3_client():
    """Return a cached boto3 S3 client configured for Supabase Storage."""
    import boto3
    from botocore.config import Config

    endpoint = (os.getenv("S3_ENDPOINT") or "").strip()
    region = (os.getenv("S3_REGION") or "ap-southeast-2").strip()
    access_key = (os.getenv("S3_ACCESS_KEY_ID") or "").strip()
    secret_key = (os.getenv("S3_SECRET_ACCESS_KEY") or "").strip()

    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
            connect_timeout=10,
            read_timeout=20,
        ),
    )


def clear_storage_client_cache() -> None:
    """Reset the cached S3 client (primarily for tests)."""
    _get_s3_client.cache_clear()


def upload_bytes(
    bucket: str,
    key: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> bool:
    """Upload raw bytes to a Supabase S3 bucket.

    Returns True on success, False if unconfigured or on upload failure.
    """
    if not is_storage_configured() or not data:
        return False
    clean_key = key.lstrip("/")
    try:
        client = _get_s3_client()
        client.put_object(
            Bucket=bucket,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
        )
        return True
    except Exception as exc:
        logger.warning("Supabase S3 upload failed (%s/%s): %s", bucket, clean_key, exc)
        return False


def download_bytes(bucket: str, key: str) -> bytes | None:
    """Download raw bytes from a Supabase S3 bucket, or None if missing/unconfigured."""
    if not is_storage_configured() or not key:
        return None
    clean_key = key.lstrip("/")
    try:
        client = _get_s3_client()
        resp = client.get_object(Bucket=bucket, Key=clean_key)
        body = resp.get("Body")
        return body.read() if body is not None else None
    except Exception as exc:
        logger.warning("Supabase S3 download failed (%s/%s): %s", bucket, clean_key, exc)
        return None


def delete_bytes(bucket: str, key: str) -> bool:
    """Delete an object from a Supabase S3 bucket.

    Returns True if the delete call succeeded, False otherwise.
    """
    if not is_storage_configured() or not key:
        return False
    clean_key = key.lstrip("/")
    try:
        client = _get_s3_client()
        client.delete_object(Bucket=bucket, Key=clean_key)
        return True
    except Exception as exc:
        logger.warning("Supabase S3 delete failed (%s/%s): %s", bucket, clean_key, exc)
        return False
