"""Client-side local app user storage for medicine images keyed by backend image ID."""

import os
from io import BytesIO
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps, UnidentifiedImageError


def _normalize_jpeg(raw_bytes: bytes, max_dim: int = 1600, quality: int = 85) -> bytes:
    """Normalize raw photo bytes into EXIF-oriented RGB JPEG bytes for reliable local rendering."""
    try:
        with Image.open(BytesIO(raw_bytes)) as opened:
            oriented = ImageOps.exif_transpose(opened)
            if oriented.mode in ("RGBA", "LA") or (
                oriented.mode == "P" and "transparency" in oriented.info
            ):
                rgba = oriented.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            else:
                rgb = oriented.convert("RGB") if oriented.mode != "RGB" else oriented
            rgb.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            out = BytesIO()
            rgb.save(out, format="JPEG", quality=quality)
            return out.getvalue()
    except (UnidentifiedImageError, OSError):
        return raw_bytes


def _user_images_dir(phone_number: str, base_dir: Optional[Path] = None) -> Path:
    root = base_dir or Path(
        os.getenv("FLET_APP_STORAGE_DATA") or (Path.home() / ".medidrishti_user_data")
    )
    safe_phone = "".join(ch for ch in str(phone_number) if ch.isdigit()) or "default"
    return (root / "images" / safe_phone).resolve()


def save_local_image(
    phone_number: str,
    image_id: int,
    raw_bytes: bytes,
    *,
    base_dir: Optional[Path] = None,
) -> Path:
    """Persist binary image bytes in local app user storage under <phone>/<image_id>.jpg."""
    target_dir = _user_images_dir(phone_number, base_dir=base_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{int(image_id)}.jpg"
    target.write_bytes(_normalize_jpeg(raw_bytes))
    return target


def load_local_image(
    phone_number: str,
    image_id: int,
    *,
    base_dir: Optional[Path] = None,
) -> Optional[bytes]:
    """Read binary image bytes from local app user storage if present."""
    target = _user_images_dir(phone_number, base_dir=base_dir) / f"{int(image_id)}.jpg"
    if target.is_file():
        return target.read_bytes()
    return None


def delete_local_image(
    phone_number: str,
    image_id: int,
    *,
    base_dir: Optional[Path] = None,
) -> bool:
    """Delete local image file for image_id from app user storage."""
    target = _user_images_dir(phone_number, base_dir=base_dir) / f"{int(image_id)}.jpg"
    if target.is_file():
        target.unlink()
        return True
    return False
