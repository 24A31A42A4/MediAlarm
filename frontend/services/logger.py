"""Lightweight console debug logger for the MediDrishti AI Flet frontend."""

from collections import deque
from datetime import datetime

_MAX_LOG_ENTRIES = 200
_LOG_BUFFER: deque[str] = deque(maxlen=_MAX_LOG_ENTRIES)


def log_debug(tag: str, message: str) -> str:
    """Print a timestamped console log line and store it in the in-memory ring buffer."""
    stamp = datetime.now().strftime("%H:%M:%S")
    entry = f"[{stamp}] [{tag.upper()}] {message}"
    _LOG_BUFFER.append(entry)
    print(entry, flush=True)
    return entry


def get_debug_logs() -> list[str]:
    """Return recent frontend console log lines in chronological order."""
    return list(_LOG_BUFFER)


def clear_debug_logs() -> None:
    """Clear stored frontend console log lines."""
    _LOG_BUFFER.clear()
