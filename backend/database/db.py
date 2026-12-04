"""Database persistence layer (Supabase PostgreSQL via DATABASE_URL/SUPABASE_DB_URL or local SQLite)."""

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from backend.database.schemas import (
    ImageSource,
    DailyAdherenceItem,
    LanguagePreference,
    MedicineAdherenceItem,
    MedicineInfo,
    MonthlyAnalyticsResponse,
    NotificationRecord,
    NotificationStatus,
    RegistrationRequest,
    SavedMedicineRecord,
    TodayNotificationsResponse,
    UploadedImageResponse,
    UserResponse,
    normalize_phone_number,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "medidrishti.db"


def resolve_database_url(db_path: Optional[Path] = None) -> Optional[str]:
    """Return PostgreSQL/Supabase URL when configured and no explicit SQLite db_path is requested."""
    if db_path is not None or os.getenv("MEDIDRISHTI_DB_PATH"):
        return None
    raw = (os.getenv("SUPABASE_DB_URL") or os.getenv("DATABASE_URL") or "").strip()
    if raw.startswith(("postgres://", "postgresql://")):
        return raw
    return None


def resolve_db_path(db_path: Optional[Path] = None) -> Path:
    """Resolve the SQLite database path from argument, env var, or default."""
    if db_path is not None:
        return db_path
    env_path = os.getenv("MEDIDRISHTI_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


class _PgCursor:
    """Minimal sqlite3.Cursor-compatible wrapper around a psycopg cursor."""

    def __init__(self, cur: Any, lastrowid: Optional[int] = None) -> None:
        self._cur = cur
        self.lastrowid = lastrowid

    def fetchone(self) -> Any:
        return self._cur.fetchone()

    def fetchall(self) -> list[Any]:
        return self._cur.fetchall()


class _PgConnection:
    """Minimal sqlite3.Connection-compatible wrapper around a psycopg connection."""

    def __init__(self, conn: Any) -> None:
        self._conn = conn

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> _PgCursor:
        pg_sql = sql.replace("?", "%s")
        stripped = pg_sql.lstrip().upper()
        lastrowid: Optional[int] = None
        if (
            stripped.startswith("INSERT INTO ")
            and "RETURNING " not in stripped
            and "ON CONFLICT" not in stripped
            and not stripped.startswith("INSERT INTO USERS")
        ):
            pg_sql = pg_sql.rstrip().rstrip(";") + " RETURNING id"
            cur = self._conn.execute(pg_sql, params)
            row = cur.fetchone()
            if row and "id" in row:
                lastrowid = int(row["id"])
            return _PgCursor(cur, lastrowid=lastrowid)
        cur = self._conn.execute(pg_sql, params)
        return _PgCursor(cur)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()


_PG_POOLS: dict[str, Any] = {}


def _get_pg_pool(db_url: str) -> Any:
    """Return or initialize a persistent psycopg_pool.ConnectionPool for db_url."""
    pool = _PG_POOLS.get(db_url)
    if pool is None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(
            db_url,
            min_size=1,
            max_size=5,
            max_lifetime=300,
            kwargs={"row_factory": dict_row, "prepare_threshold": None},
        )
        _PG_POOLS[db_url] = pool
    return pool


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Iterator[Any]:
    """Yield a pooled PostgreSQL (Supabase) or SQLite connection cleanly."""
    db_url = resolve_database_url(db_path)
    if db_url:
        try:
            pool = _get_pg_pool(db_url)
            with pool.connection() as raw_conn:
                conn = _PgConnection(raw_conn)
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
            return
        except ImportError:
            import psycopg
            from psycopg.rows import dict_row

            raw_conn = psycopg.connect(db_url, row_factory=dict_row, prepare_threshold=None)
            conn = _PgConnection(raw_conn)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
            return

    resolved = resolve_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(resolved)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_POSTGRES_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS users (
        phone_number TEXT PRIMARY KEY,
        language_preference TEXT CHECK (
            language_preference IS NULL OR language_preference IN ('en', 'hi', 'te')
        ),
        full_name TEXT,
        age INTEGER CHECK (age IS NULL OR (age >= 0 AND age <= 150)),
        gender TEXT CHECK (gender IS NULL OR gender IN ('male', 'female')),
        breakfast_time TEXT,
        lunch_time TEXT,
        dinner_time TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS medicine_images (
        id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        scan_id TEXT NOT NULL,
        phone_number TEXT NOT NULL REFERENCES users(phone_number) ON DELETE CASCADE,
        file_path TEXT NOT NULL DEFAULT 'local',
        source TEXT NOT NULL CHECK (source IN ('camera', 'gallery')),
        mime_type TEXT NOT NULL DEFAULT 'image/jpeg',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS extracted_medicines (
        id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        phone_number TEXT NOT NULL REFERENCES users(phone_number) ON DELETE CASCADE,
        image_ids_json TEXT NOT NULL,
        name TEXT,
        strength TEXT,
        color TEXT,
        purpose TEXT,
        when_to_take TEXT,
        time_slots_json TEXT NOT NULL,
        when_not_to_take TEXT,
        food_instruction TEXT,
        dosage TEXT,
        duration TEXT,
        duration_days INTEGER NOT NULL DEFAULT 10,
        localized_fields_json TEXT NOT NULL DEFAULT '{}',
        voice_scripts_json TEXT NOT NULL DEFAULT '{}',
        verification_status TEXT NOT NULL DEFAULT 'pending',
        language TEXT NOT NULL DEFAULT 'en',
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS notifications (
        id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        phone_number TEXT NOT NULL REFERENCES users(phone_number) ON DELETE CASCADE,
        medicine_id BIGINT NOT NULL REFERENCES extracted_medicines(id) ON DELETE CASCADE,
        scheduled_date TEXT NOT NULL,
        time_slot TEXT NOT NULL,
        scheduled_time TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'taken', 'not_taken')),
        responded_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS tts_audio_cache (
        id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
        cache_key TEXT NOT NULL,
        language TEXT NOT NULL,
        file_path TEXT NOT NULL DEFAULT 'local',
        mime_type TEXT NOT NULL DEFAULT 'audio/wav',
        medicine_id BIGINT REFERENCES extracted_medicines(id) ON DELETE CASCADE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (cache_key, language)
    )
    """,
)


def init_db(db_path: Optional[Path] = None) -> None:
    """Initialize PostgreSQL (Supabase) or SQLite schema."""
    if resolve_database_url(db_path):
        with get_connection(db_path) as conn:
            for stmt in _POSTGRES_SCHEMA_STATEMENTS:
                conn.execute(stmt)
        return

    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
        ).fetchone()
        table_sql = row["sql"] if row else ""
        if table_sql and (
            "phone_number" not in table_sql
            or "'en'" not in table_sql
            or "'other'" in table_sql
        ):
            # Upgrade legacy dev table schema while preserving compatible rows.
            if "phone_number" in table_sql:
                conn.execute("ALTER TABLE users RENAME TO _users_old")
                conn.execute(
                    """
                    CREATE TABLE users (
                        phone_number TEXT PRIMARY KEY,
                        language_preference TEXT CHECK (
                            language_preference IS NULL
                            OR language_preference IN ('en', 'hi', 'te')
                        ),
                        full_name TEXT,
                        age INTEGER CHECK (age IS NULL OR (age >= 0 AND age <= 150)),
                        gender TEXT CHECK (gender IS NULL OR gender IN ('male', 'female')),
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    INSERT INTO users (phone_number, language_preference, full_name, age, gender, created_at)
                    SELECT
                        phone_number,
                        language_preference,
                        full_name,
                        age,
                        CASE WHEN gender IN ('male', 'female') THEN gender ELSE NULL END,
                        created_at
                    FROM _users_old
                    """
                )
                conn.execute("DROP TABLE _users_old")
            else:
                conn.execute("DROP TABLE users")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                phone_number TEXT PRIMARY KEY,
                language_preference TEXT CHECK (
                    language_preference IS NULL OR language_preference IN ('en', 'hi', 'te')
                ),
                full_name TEXT,
                age INTEGER CHECK (age IS NULL OR (age >= 0 AND age <= 150)),
                gender TEXT CHECK (gender IS NULL OR gender IN ('male', 'female')),
                breakfast_time TEXT,
                lunch_time TEXT,
                dinner_time TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        existing_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        for col_name in ("breakfast_time", "lunch_time", "dinner_time"):
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col_name} TEXT")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS medicine_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_id TEXT NOT NULL,
                phone_number TEXT NOT NULL,
                file_path TEXT NOT NULL,
                source TEXT NOT NULL CHECK (source IN ('camera', 'gallery')),
                mime_type TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (phone_number) REFERENCES users(phone_number)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS extracted_medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone_number TEXT NOT NULL,
                image_ids_json TEXT NOT NULL,
                name TEXT,
                strength TEXT,
                color TEXT,
                purpose TEXT,
                when_to_take TEXT,
                time_slots_json TEXT NOT NULL,
                when_not_to_take TEXT,
                food_instruction TEXT,
                dosage TEXT,
                duration TEXT,
                duration_days INTEGER NOT NULL DEFAULT 10,
                localized_fields_json TEXT NOT NULL DEFAULT '{}',
                voice_scripts_json TEXT NOT NULL DEFAULT '{}',
                verification_status TEXT NOT NULL DEFAULT 'pending',
                language TEXT NOT NULL DEFAULT 'en',
                created_at TEXT NOT NULL,
                FOREIGN KEY (phone_number) REFERENCES users(phone_number)
            )
            """
        )
        med_cols = {
            row[1]
            for row in conn.execute("PRAGMA table_info(extracted_medicines)").fetchall()
        }
        if "voice_scripts_json" not in med_cols:
            conn.execute(
                "ALTER TABLE extracted_medicines ADD COLUMN voice_scripts_json TEXT NOT NULL DEFAULT '{}'"
            )
        if "localized_fields_json" not in med_cols:
            conn.execute(
                "ALTER TABLE extracted_medicines ADD COLUMN localized_fields_json TEXT NOT NULL DEFAULT '{}'"
            )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone_number TEXT NOT NULL,
                medicine_id INTEGER NOT NULL,
                scheduled_date TEXT NOT NULL,
                time_slot TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'taken', 'not_taken')),
                responded_at TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (phone_number) REFERENCES users(phone_number),
                FOREIGN KEY (medicine_id) REFERENCES extracted_medicines(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tts_audio_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cache_key TEXT NOT NULL,
                language TEXT NOT NULL,
                file_path TEXT NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'audio/wav',
                medicine_id INTEGER,
                created_at TEXT NOT NULL,
                UNIQUE(cache_key, language)
            )
            """
        )
        tts_cols = {
            r["name"] for r in conn.execute("PRAGMA table_info(tts_audio_cache)").fetchall()
        }
        if "audio_blob" in tts_cols or "file_path" not in tts_cols:
            conn.execute("DROP TABLE tts_audio_cache")
            conn.execute(
                """
                CREATE TABLE tts_audio_cache (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    cache_key TEXT NOT NULL,
                    language TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    mime_type TEXT NOT NULL DEFAULT 'audio/wav',
                    medicine_id INTEGER,
                    created_at TEXT NOT NULL,
                    UNIQUE(cache_key, language)
                )
                """
            )
        elif "medicine_id" not in tts_cols:
            conn.execute("ALTER TABLE tts_audio_cache ADD COLUMN medicine_id INTEGER")


_USER_SELECT_COLS = (
    "phone_number, language_preference, full_name, age, gender, "
    "breakfast_time, lunch_time, dinner_time, created_at"
)


def _to_iso(val: Any) -> Optional[str]:
    """Convert Postgres datetime/TIMESTAMPTZ or SQLite str values to ISO-8601 string."""
    if val is None:
        return None
    return val.isoformat() if hasattr(val, "isoformat") else str(val)


def _row_to_user(row: Any) -> UserResponse:
    return UserResponse(
        phone_number=row["phone_number"],
        language_preference=row["language_preference"],
        full_name=row["full_name"],
        age=row["age"],
        gender=row["gender"],
        breakfast_time=row["breakfast_time"],
        lunch_time=row["lunch_time"],
        dinner_time=row["dinner_time"],
        created_at=_to_iso(row["created_at"]) or "",
    )


def create_user(
    payload: RegistrationRequest,
    db_path: Optional[Path] = None,
) -> UserResponse:
    """Insert or update a user keyed by phone_number and return the record."""
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO users (
                phone_number, language_preference, full_name, age, gender,
                breakfast_time, lunch_time, dinner_time, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(phone_number) DO UPDATE SET
                language_preference = COALESCE(excluded.language_preference, users.language_preference),
                full_name = COALESCE(excluded.full_name, users.full_name),
                age = COALESCE(excluded.age, users.age),
                gender = COALESCE(excluded.gender, users.gender),
                breakfast_time = CASE
                    WHEN excluded.full_name IS NOT NULL THEN excluded.breakfast_time
                    ELSE users.breakfast_time
                END,
                lunch_time = CASE
                    WHEN excluded.full_name IS NOT NULL THEN excluded.lunch_time
                    ELSE users.lunch_time
                END,
                dinner_time = CASE
                    WHEN excluded.full_name IS NOT NULL THEN excluded.dinner_time
                    ELSE users.dinner_time
                END
            """,
            (
                payload.phone_number,
                payload.language_preference.value if payload.language_preference else None,
                payload.full_name,
                payload.age,
                payload.gender.value if payload.gender else None,
                payload.breakfast_time,
                payload.lunch_time,
                payload.dinner_time,
                created_at,
            ),
        )
        row = conn.execute(
            f"SELECT {_USER_SELECT_COLS} FROM users WHERE phone_number = ?",
            (payload.phone_number,),
        ).fetchone()
        for slot_name, meal_time in (
            ("morning", row["breakfast_time"]),
            ("afternoon", row["lunch_time"]),
            ("evening", row["dinner_time"]),
        ):
            if meal_time:
                conn.execute(
                    """
                    UPDATE notifications
                    SET scheduled_time = ?
                    WHERE phone_number = ? AND time_slot = ? AND status = 'pending'
                    """,
                    (meal_time, payload.phone_number, slot_name),
                )
    return _row_to_user(row)


def get_user(
    phone_number: str,
    db_path: Optional[Path] = None,
) -> Optional[UserResponse]:
    """Fetch a user by normalized phone_number, returning None when missing."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        row = conn.execute(
            f"SELECT {_USER_SELECT_COLS} FROM users WHERE phone_number = ?",
            (normalized,),
        ).fetchone()
    return _row_to_user(row) if row is not None else None


def list_users(db_path: Optional[Path] = None) -> list[UserResponse]:
    """List all registered users ordered by created_at."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT {_USER_SELECT_COLS} FROM users ORDER BY created_at"
        ).fetchall()
    return [_row_to_user(row) for row in rows]


def is_registration_complete(user: Optional[UserResponse]) -> bool:
    """Return True when all required registration profile fields are populated."""
    return (
        user is not None
        and user.language_preference is not None
        and bool(user.full_name)
        and user.age is not None
        and user.gender is not None
    )


def _row_to_image(row: sqlite3.Row) -> UploadedImageResponse:
    return UploadedImageResponse(
        id=row["id"],
        scan_id=row["scan_id"],
        phone_number=row["phone_number"],
        file_path=row["file_path"],
        source=row["source"],
        mime_type=row["mime_type"],
        created_at=_to_iso(row["created_at"]) or "",
    )


def save_medicine_image_record(
    *,
    scan_id: str,
    phone_number: str,
    file_path: str,
    source: ImageSource,
    mime_type: str,
    db_path: Optional[Path] = None,
) -> UploadedImageResponse:
    """Persist metadata for an uploaded medicine image linked to phone_number."""
    normalized = normalize_phone_number(phone_number)
    created_at = datetime.now(timezone.utc).isoformat()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO medicine_images (
                scan_id, phone_number, file_path, source, mime_type, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (scan_id, normalized, file_path, source.value, mime_type, created_at),
        )
        row = conn.execute(
            """
            SELECT id, scan_id, phone_number, file_path, source, mime_type, created_at
            FROM medicine_images WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
    return _row_to_image(row)


def list_user_images(
    phone_number: str,
    db_path: Optional[Path] = None,
) -> list[UploadedImageResponse]:
    """List uploaded medicine image records for a user ordered newest first."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, scan_id, phone_number, file_path, source, mime_type, created_at
            FROM medicine_images WHERE phone_number = ?
            ORDER BY id DESC
            """,
            (normalized,),
        ).fetchall()
    return [_row_to_image(row) for row in rows]


def get_user_image_by_id(
    image_id: int,
    phone_number: str,
    db_path: Optional[Path] = None,
) -> Optional[UploadedImageResponse]:
    """Fetch a single uploaded medicine image record owned by phone_number."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, scan_id, phone_number, file_path, source, mime_type, created_at
            FROM medicine_images WHERE id = ? AND phone_number = ?
            """,
            (image_id, normalized),
        ).fetchone()
    return _row_to_image(row) if row is not None else None


def update_medicine_image_file_path(
    image_id: int,
    phone_number: str,
    file_path: str,
    db_path: Optional[Path] = None,
) -> Optional[UploadedImageResponse]:
    """Update the stored object key / file_path for a user's medicine image."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE medicine_images
            SET file_path = ?
            WHERE id = ? AND phone_number = ?
            """,
            (file_path, image_id, normalized),
        )
        row = conn.execute(
            """
            SELECT id, scan_id, phone_number, file_path, source, mime_type, created_at
            FROM medicine_images WHERE id = ? AND phone_number = ?
            """,
            (image_id, normalized),
        ).fetchone()
    return _row_to_image(row) if row is not None else None


def delete_user_image_by_id(
    image_id: int,
    phone_number: str,
    db_path: Optional[Path] = None,
) -> Optional[UploadedImageResponse]:
    """Delete an uploaded medicine image record owned by phone_number and return it."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, scan_id, phone_number, file_path, source, mime_type, created_at
            FROM medicine_images WHERE id = ? AND phone_number = ?
            """,
            (image_id, normalized),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "DELETE FROM medicine_images WHERE id = ? AND phone_number = ?",
            (image_id, normalized),
        )
    return _row_to_image(row)


DEFAULT_REMINDER_DAYS = 10


def parse_duration_days(duration: Optional[str]) -> int:
    """Parse duration text into positive days count, defaulting to 10 days."""
    if not duration:
        return DEFAULT_REMINDER_DAYS
    text = duration.strip().lower()
    match = re.search(r"(\d+)", text)
    if not match:
        return DEFAULT_REMINDER_DAYS
    val = int(match.group(1))
    if val <= 0:
        return DEFAULT_REMINDER_DAYS
    if "week" in text or "వార" in text or "सप्ताह" in text or "हफ्त" in text:
        return min(val * 7, 90)
    if "month" in text or "నెల" in text or "माह" in text or "महीन" in text:
        return min(val * 30, 90)
    return min(val, 90)


def _slot_scheduled_time(user: Optional[UserResponse], time_slot: str) -> str:
    if time_slot == "morning":
        return (user.breakfast_time if user and user.breakfast_time else None) or "08:00 AM"
    if time_slot == "afternoon":
        return (user.lunch_time if user and user.lunch_time else None) or "01:00 PM"
    if time_slot == "evening":
        return (user.dinner_time if user and user.dinner_time else None) or "08:00 PM"
    return "09:00 AM"


def _row_to_saved_medicine(row: sqlite3.Row) -> SavedMedicineRecord:
    return SavedMedicineRecord(
        id=row["id"],
        phone_number=row["phone_number"],
        image_ids=json.loads(row["image_ids_json"] or "[]"),
        name=row["name"],
        strength=row["strength"],
        color=row["color"],
        purpose=row["purpose"],
        when_to_take=row["when_to_take"],
        time_slots=json.loads(row["time_slots_json"] or "[]"),
        when_not_to_take=row["when_not_to_take"],
        food_instruction=row["food_instruction"],
        dosage=row["dosage"],
        duration=row["duration"],
        duration_days=row["duration_days"],
        localized_fields=json.loads(row["localized_fields_json"] or "{}"),
        voice_scripts=json.loads(row["voice_scripts_json"] or "{}"),
        verification_status=row["verification_status"],
        language=row["language"],
        created_at=_to_iso(row["created_at"]) or "",
    )


def _row_to_notification(row: sqlite3.Row) -> NotificationRecord:
    return NotificationRecord(
        id=row["id"],
        phone_number=row["phone_number"],
        medicine_id=row["medicine_id"],
        medicine_name=row["medicine_name"],
        strength=row["strength"],
        color=row["color"],
        food_instruction=row["food_instruction"],
        dosage=row["dosage"],
        image_ids=json.loads(row["image_ids_json"] or "[]"),
        scheduled_date=row["scheduled_date"],
        time_slot=row["time_slot"],
        scheduled_time=row["scheduled_time"],
        status=row["status"],
        responded_at=_to_iso(row["responded_at"]),
        created_at=_to_iso(row["created_at"]) or "",
    )


def clear_user_medicines_and_notifications(
    phone_number: str,
    db_path: Optional[Path] = None,
) -> None:
    """Clear all saved medicines and notifications for a user before fresh extraction."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM notifications WHERE phone_number = ?", (normalized,))
        conn.execute("DELETE FROM extracted_medicines WHERE phone_number = ?", (normalized,))


def save_extracted_medicines_and_notifications(
    phone_number: str,
    medicines: list[MedicineInfo],
    *,
    language: LanguagePreference = LanguagePreference.ENGLISH,
    user: Optional[UserResponse] = None,
    start_date: Optional[date] = None,
    db_path: Optional[Path] = None,
) -> list[SavedMedicineRecord]:
    """Persist extracted medicines in SQLite (notification scheduling temporarily commented out)."""
    normalized = normalize_phone_number(phone_number)
    created_at = datetime.now(timezone.utc).isoformat()

    saved: list[SavedMedicineRecord] = []
    with get_connection(db_path) as conn:
        # Clear prior notifications and medicines for this phone before saving fresh medicines
        conn.execute("DELETE FROM notifications WHERE phone_number = ?", (normalized,))
        conn.execute("DELETE FROM extracted_medicines WHERE phone_number = ?", (normalized,))

        for med in medicines:
            duration_days = parse_duration_days(med.duration)
            cursor = conn.execute(
                """
                INSERT INTO extracted_medicines (
                    phone_number, image_ids_json, name, strength, color, purpose,
                    when_to_take, time_slots_json, when_not_to_take, food_instruction,
                    dosage, duration, duration_days, localized_fields_json, voice_scripts_json, verification_status, language, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized,
                    json.dumps(med.image_ids),
                    med.name,
                    med.strength,
                    med.color,
                    med.purpose,
                    med.when_to_take,
                    json.dumps(med.time_slots),
                    med.when_not_to_take,
                    med.food_instruction,
                    med.dosage,
                    med.duration,
                    duration_days,
                    json.dumps(med.localized_fields.model_dump(), ensure_ascii=False),
                    json.dumps(med.voice_scripts.model_dump(), ensure_ascii=False),
                    med.verification_status,
                    language.value,
                    created_at,
                ),
            )
            med_id = cursor.lastrowid
            row = conn.execute(
                "SELECT * FROM extracted_medicines WHERE id = ?",
                (med_id,),
            ).fetchone()
            saved.append(_row_to_saved_medicine(row))

            base_date = start_date or datetime.now().date()
            slots = list(med.time_slots) if med.time_slots else ["unscheduled"]
            for day_offset in range(duration_days):
                sched_date = (base_date + timedelta(days=day_offset)).isoformat()
                for slot in slots:
                    sched_time = _slot_scheduled_time(user, slot)
                    conn.execute(
                        """
                        INSERT INTO notifications (
                            phone_number, medicine_id, scheduled_date, time_slot,
                            scheduled_time, status, created_at
                        )
                        VALUES (?, ?, ?, ?, ?, 'pending', ?)
                        """,
                        (normalized, med_id, sched_date, slot, sched_time, created_at),
                    )
    return saved


def list_saved_medicines(
    phone_number: str,
    db_path: Optional[Path] = None,
) -> list[SavedMedicineRecord]:
    """Return latest persisted extracted medicines for the user."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT * FROM extracted_medicines
            WHERE phone_number = ?
            ORDER BY id ASC
            """,
            (normalized,),
        ).fetchall()
    return [_row_to_saved_medicine(row) for row in rows]


def get_today_notifications(
    phone_number: str,
    *,
    target_date: Optional[date] = None,
    db_path: Optional[Path] = None,
) -> TodayNotificationsResponse:
    """Return all scheduled notifications and not-taken items for today."""
    normalized = normalize_phone_number(phone_number)
    day_str = (target_date or datetime.now().date()).isoformat()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                n.id, n.phone_number, n.medicine_id, n.scheduled_date, n.time_slot,
                n.scheduled_time, n.status, n.responded_at, n.created_at,
                m.name AS medicine_name, m.strength, m.color, m.food_instruction,
                m.dosage, m.image_ids_json
            FROM notifications n
            JOIN extracted_medicines m ON m.id = n.medicine_id
            WHERE n.phone_number = ? AND n.scheduled_date = ?
            ORDER BY n.id ASC
            """,
            (normalized, day_str),
        ).fetchall()
    items = [_row_to_notification(row) for row in rows]
    not_taken = [item for item in items if item.status == "not_taken"]
    return TodayNotificationsResponse(
        date=day_str,
        notifications=items,
        not_taken_today=not_taken,
    )


def get_monthly_analytics(
    phone_number: str,
    *,
    month: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> MonthlyAnalyticsResponse:
    """Compute monthly and overall (ever) medication adherence analytics for a user."""
    normalized = normalize_phone_number(phone_number)
    target_month = (month or datetime.now().strftime("%Y-%m")).strip()
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                n.medicine_id, n.scheduled_date, n.status,
                m.name AS medicine_name, m.strength
            FROM notifications n
            JOIN extracted_medicines m ON m.id = n.medicine_id
            WHERE n.phone_number = ?
            ORDER BY n.scheduled_date DESC, n.id ASC
            """,
            (normalized,),
        ).fetchall()

    def _pct(taken: int, not_taken: int, total: int) -> int:
        responded = taken + not_taken
        denom = responded if responded > 0 else total
        return int(round((taken / denom) * 100)) if denom > 0 else 0

    ever_total = len(rows)
    ever_taken = sum(1 for r in rows if r["status"] == "taken")
    ever_not_taken = sum(1 for r in rows if r["status"] == "not_taken")

    month_rows = [r for r in rows if str(r["scheduled_date"] or "").startswith(target_month)]
    total_scheduled = len(month_rows)
    taken_count = sum(1 for r in month_rows if r["status"] == "taken")
    not_taken_count = sum(1 for r in month_rows if r["status"] == "not_taken")
    pending_count = sum(1 for r in month_rows if r["status"] == "pending")

    med_buckets: dict[int, dict[str, Any]] = {}
    day_buckets: dict[str, dict[str, int]] = {}
    for r in month_rows:
        mid = int(r["medicine_id"])
        st = str(r["status"] or "pending")
        if mid not in med_buckets:
            med_buckets[mid] = {
                "medicine_id": mid,
                "medicine_name": str(r["medicine_name"] or "Medicine"),
                "strength": r["strength"],
                "taken": 0,
                "not_taken": 0,
                "pending": 0,
                "total": 0,
            }
        b = med_buckets[mid]
        b["total"] += 1
        if st in ("taken", "not_taken", "pending"):
            b[st] += 1

        d_str = str(r["scheduled_date"] or "")
        if d_str not in day_buckets:
            day_buckets[d_str] = {"taken": 0, "not_taken": 0, "pending": 0, "total": 0}
        dbk = day_buckets[d_str]
        dbk["total"] += 1
        if st in ("taken", "not_taken", "pending"):
            dbk[st] += 1

    by_medicine = [
        MedicineAdherenceItem(
            **b,
            adherence_pct=_pct(b["taken"], b["not_taken"], b["total"]),
        )
        for b in sorted(med_buckets.values(), key=lambda x: x["medicine_name"].lower())
    ]
    by_day = [
        DailyAdherenceItem(date=d_str, **vals)
        for d_str, vals in sorted(day_buckets.items(), reverse=True)[:14]
    ]

    return MonthlyAnalyticsResponse(
        month=target_month,
        total_scheduled=total_scheduled,
        taken_count=taken_count,
        not_taken_count=not_taken_count,
        pending_count=pending_count,
        adherence_pct=_pct(taken_count, not_taken_count, total_scheduled),
        ever_total=ever_total,
        ever_taken=ever_taken,
        ever_not_taken=ever_not_taken,
        ever_adherence_pct=_pct(ever_taken, ever_not_taken, ever_total),
        by_medicine=by_medicine,
        by_day=by_day,
    )


def update_notifications_status(
    phone_number: str,
    notification_ids: list[int],
    status: NotificationStatus,
    db_path: Optional[Path] = None,
) -> list[NotificationRecord]:
    """Update Taken / Not Taken status on notifications owned by phone_number."""
    normalized = normalize_phone_number(phone_number)
    responded_at = datetime.now(timezone.utc).isoformat()
    placeholders = ",".join("?" for _ in notification_ids)
    with get_connection(db_path) as conn:
        conn.execute(
            f"""
            UPDATE notifications
            SET status = ?, responded_at = ?
            WHERE phone_number = ? AND id IN ({placeholders})
            """,
            (status, responded_at, normalized, *notification_ids),
        )
        rows = conn.execute(
            f"""
            SELECT
                n.id, n.phone_number, n.medicine_id, n.scheduled_date, n.time_slot,
                n.scheduled_time, n.status, n.responded_at, n.created_at,
                m.name AS medicine_name, m.strength, m.color, m.food_instruction,
                m.dosage, m.image_ids_json
            FROM notifications n
            JOIN extracted_medicines m ON m.id = n.medicine_id
            WHERE n.phone_number = ? AND n.id IN ({placeholders})
            ORDER BY n.id ASC
            """,
            (normalized, *notification_ids),
        ).fetchall()
    return [_row_to_notification(row) for row in rows]


def snooze_notifications(
    phone_number: str,
    notification_ids: list[int],
    scheduled_time: str,
    target_date: Optional[date] = None,
    db_path: Optional[Path] = None,
) -> list[NotificationRecord]:
    """Persist snoozed scheduled_time ONLY on the targeted today notification ID(s) (future days have separate IDs)."""
    normalized = normalize_phone_number(phone_number)
    placeholders = ",".join("?" for _ in notification_ids)
    with get_connection(db_path) as conn:
        conn.execute(
            f"""
            UPDATE notifications
            SET scheduled_time = ?, status = 'pending'
            WHERE phone_number = ? AND id IN ({placeholders})
            """,
            (scheduled_time.strip(), normalized, *notification_ids),
        )
        rows = conn.execute(
            f"""
            SELECT
                n.id, n.phone_number, n.medicine_id, n.scheduled_date, n.time_slot,
                n.scheduled_time, n.status, n.responded_at, n.created_at,
                m.name AS medicine_name, m.strength, m.color, m.food_instruction,
                m.dosage, m.image_ids_json
            FROM notifications n
            JOIN extracted_medicines m ON m.id = n.medicine_id
            WHERE n.phone_number = ? AND n.id IN ({placeholders})
            ORDER BY n.id ASC
            """,
            (normalized, *notification_ids),
        ).fetchall()
    return [_row_to_notification(row) for row in rows]


def get_voice_record_id(
    cache_key: str,
    language: str,
    db_path: Optional[Path] = None,
) -> Optional[int]:
    """Return persisted voice record ID for (cache_key, language) if present."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM tts_audio_cache WHERE cache_key = ? AND language = ?",
            (cache_key, language),
        ).fetchone()
    return int(row["id"]) if row is not None else None


def get_voice_record_by_cache_key(
    cache_key: str,
    language: str,
    db_path: Optional[Path] = None,
) -> Optional[tuple[int, str]]:
    """Return (voice_id, file_path) for a cached voice record if present."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, file_path FROM tts_audio_cache WHERE cache_key = ? AND language = ?",
            (cache_key, language),
        ).fetchone()
    if row is None:
        return None
    return int(row["id"]), str(row["file_path"] or "local")


def list_voice_file_paths_for_medicine(
    medicine_id: int,
    db_path: Optional[Path] = None,
) -> list[str]:
    """Return stored file_path keys for all voice records linked to a medicine."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT file_path FROM tts_audio_cache WHERE medicine_id = ?",
            (medicine_id,),
        ).fetchall()
    return [str(row["file_path"]) for row in rows if row["file_path"]]


def register_voice_record(
    cache_key: str,
    language: str,
    *,
    mime_type: str = "audio/wav",
    medicine_id: Optional[int] = None,
    file_path: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> int:
    """Register or update a voice record in the database."""
    created_at = datetime.now(timezone.utc).isoformat()
    initial_path = file_path or "local"
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO tts_audio_cache (cache_key, language, file_path, mime_type, medicine_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key, language) DO UPDATE SET
                file_path = COALESCE(?, tts_audio_cache.file_path),
                mime_type = excluded.mime_type,
                medicine_id = COALESCE(excluded.medicine_id, tts_audio_cache.medicine_id)
            """,
            (cache_key, language, initial_path, mime_type, medicine_id, created_at, file_path),
        )
        row = conn.execute(
            "SELECT id FROM tts_audio_cache WHERE cache_key = ? AND language = ?",
            (cache_key, language),
        ).fetchone()
    return int(row["id"])


def delete_saved_medicine(
    phone_number: str,
    medicine_id: int,
    db_path: Optional[Path] = None,
) -> tuple[bool, list[int]]:
    """Delete a saved medicine, its notifications, and return its linked local voice IDs."""
    normalized = normalize_phone_number(phone_number)
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM extracted_medicines WHERE id = ? AND phone_number = ?",
            (medicine_id, normalized),
        ).fetchone()
        if existing is None:
            return False, []
        tts_rows = conn.execute(
            "SELECT id FROM tts_audio_cache WHERE medicine_id = ?",
            (medicine_id,),
        ).fetchall()
        voice_ids = [int(row["id"]) for row in tts_rows]
        conn.execute("DELETE FROM tts_audio_cache WHERE medicine_id = ?", (medicine_id,))
        conn.execute(
            "DELETE FROM notifications WHERE medicine_id = ? AND phone_number = ?",
            (medicine_id, normalized),
        )
        conn.execute(
            "DELETE FROM extracted_medicines WHERE id = ? AND phone_number = ?",
            (medicine_id, normalized),
        )
    return True, voice_ids
