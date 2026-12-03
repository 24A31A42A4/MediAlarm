"""Client-side local app user storage for synthesized medicine voice WAV files."""

import json
import os
from pathlib import Path
from typing import Any, Optional


def _user_voice_dir(phone_number: str, base_dir: Optional[Path] = None) -> Path:
    root = base_dir or Path(
        os.getenv("FLET_APP_STORAGE_DATA") or (Path.home() / ".medidrishti_user_data")
    )
    safe_phone = "".join(ch for ch in str(phone_number) if ch.isdigit()) or "default"
    return (root / "voice" / safe_phone).resolve()


def _read_index(voice_dir: Path) -> dict[str, Any]:
    index_path = voice_dir / "index.json"
    if not index_path.is_file():
        return {"keys": {}, "medicines": {}}
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "keys": dict(data.get("keys") or {}),
                "medicines": dict(data.get("medicines") or {}),
            }
    except (OSError, ValueError):
        pass
    return {"keys": {}, "medicines": {}}


def _write_index(voice_dir: Path, index: dict[str, Any]) -> None:
    index_path = voice_dir / "index.json"
    index_path.write_text(json.dumps(index), encoding="utf-8")


def save_local_voice(
    phone_number: str,
    voice_id: Optional[int],
    wav_bytes: bytes,
    *,
    lookup_key: Optional[str] = None,
    medicine_id: Optional[int] = None,
    base_dir: Optional[Path] = None,
) -> Path:
    """Persist WAV audio bytes locally under <phone>/<voice_id>.wav and update index."""
    target_dir = _user_voice_dir(phone_number, base_dir=base_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    if voice_id is not None:
        filename = f"{int(voice_id)}.wav"
    else:
        safe_key = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (lookup_key or "voice"))
        filename = f"{safe_key}.wav"
    target = target_dir / filename
    target.write_bytes(wav_bytes)

    if lookup_key or medicine_id is not None:
        index = _read_index(target_dir)
        if lookup_key:
            index["keys"][lookup_key] = filename
        if medicine_id is not None:
            med_key = str(int(medicine_id))
            existing = list(index["medicines"].get(med_key) or [])
            if filename not in existing:
                existing.append(filename)
            index["medicines"][med_key] = existing
        _write_index(target_dir, index)
    return target


def load_local_voice(
    phone_number: str,
    voice_id: int,
    *,
    base_dir: Optional[Path] = None,
) -> Optional[bytes]:
    """Read WAV audio bytes by backend voice_id from local app storage if present."""
    target = _user_voice_dir(phone_number, base_dir=base_dir) / f"{int(voice_id)}.wav"
    if target.is_file():
        return target.read_bytes()
    return None


def load_local_voice_by_key(
    phone_number: str,
    lookup_key: str,
    *,
    base_dir: Optional[Path] = None,
) -> Optional[bytes]:
    """Read WAV audio bytes by logical lookup key from local app storage if present."""
    target_dir = _user_voice_dir(phone_number, base_dir=base_dir)
    index = _read_index(target_dir)
    filename = index["keys"].get(lookup_key)
    if not filename:
        return None
    target = target_dir / str(filename)
    if target.is_file():
        return target.read_bytes()
    return None


def delete_local_voices_for_medicine(
    phone_number: str,
    medicine_id: int,
    *,
    voice_ids: Optional[list[int]] = None,
    base_dir: Optional[Path] = None,
) -> int:
    """Delete local WAV files linked to medicine_id (and any backend-reported voice_ids)."""
    target_dir = _user_voice_dir(phone_number, base_dir=base_dir)
    if not target_dir.is_dir():
        return 0
    index = _read_index(target_dir)
    med_key = str(int(medicine_id))
    filenames = set(index["medicines"].pop(med_key, []) or [])
    for vid in voice_ids or []:
        filenames.add(f"{int(vid)}.wav")

    removed = 0
    for fname in filenames:
        target = target_dir / str(fname)
        if target.is_file():
            target.unlink()
            removed += 1
    index["keys"] = {k: v for k, v in index["keys"].items() if v not in filenames}
    _write_index(target_dir, index)
    return removed
