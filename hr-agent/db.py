import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv


PROJECT_DIR = Path(__file__).resolve().parent
ENV_PATH = PROJECT_DIR / ".env"
load_dotenv(ENV_PATH, override=True)

configured_db_path = (os.getenv("DB_PATH") or "").strip()
DB_PATH = Path(configured_db_path) if configured_db_path else PROJECT_DIR / "hr_agent.db"
if not DB_PATH.is_absolute():
    DB_PATH = PROJECT_DIR / DB_PATH


# Descriptive table names make the database easier to understand and maintain.
CANDIDATES_TABLE = "candidate_profiles"
INTERVIEW_ANSWERS_TABLE = "interview_answers"
INTERVIEW_SCHEDULES_TABLE = "interview_schedules"
INTERVIEW_SESSIONS_TABLE = "interview_sessions"


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _rename_legacy_tables(conn: sqlite3.Connection) -> None:
    """Rename the original generic tables without deleting existing records."""
    legacy_table_names = {
        "candidate_answers": INTERVIEW_ANSWERS_TABLE,
        "candidate_screening_answers": INTERVIEW_ANSWERS_TABLE,
        "interviews": INTERVIEW_SCHEDULES_TABLE,
        "scheduled_interviews": INTERVIEW_SCHEDULES_TABLE,
        "interview_sessions": INTERVIEW_SESSIONS_TABLE,
        "interview_session_states": INTERVIEW_SESSIONS_TABLE,
    }
    for old_name, new_name in legacy_table_names.items():
        if _table_exists(conn, old_name) and not _table_exists(conn, new_name):
            conn.execute(f'ALTER TABLE "{old_name}" RENAME TO "{new_name}"')


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _column_exists(conn: sqlite3.Connection, table_name: str, column_name: str) -> bool:
    columns = conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    return any(column[1] == column_name for column in columns)


def _ensure_candidate_links(conn: sqlite3.Connection) -> None:
    """Add nullable links to existing tables without deleting old records."""
    for table_name in (
        INTERVIEW_ANSWERS_TABLE,
        INTERVIEW_SCHEDULES_TABLE,
        INTERVIEW_SESSIONS_TABLE,
    ):
        if _table_exists(conn, table_name) and not _column_exists(
            conn, table_name, "candidate_id"
        ):
            conn.execute(
                f'ALTER TABLE "{table_name}" ADD COLUMN candidate_id INTEGER'
            )


def _backfill_candidate_links(conn: sqlite3.Connection) -> None:
    """Link old rows to candidate profiles during the safe schema migration."""
    for table_name, name_column, email_column in (
        (INTERVIEW_ANSWERS_TABLE, "candidate_name", None),
        (INTERVIEW_SCHEDULES_TABLE, "candidate_name", "candidate_email"),
        (INTERVIEW_SESSIONS_TABLE, "candidate_name", None),
    ):
        if not _table_exists(conn, table_name):
            continue
        email_select = f", {email_column} AS candidate_email" if email_column else ", '' AS candidate_email"
        rows = conn.execute(
            f"SELECT rowid, candidate_id, {name_column} AS candidate_name{email_select} "
            f"FROM {table_name} WHERE candidate_id IS NULL AND {name_column} IS NOT NULL"
        ).fetchall()
        for row in rows:
            if not str(row[2] or "").strip():
                continue
            candidate_id = _get_or_create_candidate(
                conn,
                str(row[2]),
                str(row[3] or ""),
            )
            conn.execute(
                f"UPDATE {table_name} SET candidate_id = ? WHERE rowid = ?",
                (candidate_id, row[0]),
            )


def _get_or_create_candidate(
    conn: sqlite3.Connection,
    candidate_name: str,
    candidate_email: str = "",
    candidate_phone: str = "",
) -> int:
    """Return the central candidate ID while keeping existing callers unchanged."""
    clean_name = candidate_name.strip()
    clean_email = candidate_email.strip()
    clean_phone = candidate_phone.strip()

    if clean_email:
        row = conn.execute(
            f"SELECT candidate_id FROM {CANDIDATES_TABLE} WHERE email = ? LIMIT 1",
            (clean_email,),
        ).fetchone()
    else:
        row = conn.execute(
            f"SELECT candidate_id FROM {CANDIDATES_TABLE} WHERE full_name = ? LIMIT 1",
            (clean_name,),
        ).fetchone()

    now = datetime.now(timezone.utc).isoformat()
    if row:
        candidate_id = int(row[0])
        conn.execute(
            f"""
            UPDATE {CANDIDATES_TABLE}
            SET full_name = ?, email = ?, phone = ?, updated_at = ?
            WHERE candidate_id = ?
            """,
            (clean_name, clean_email, clean_phone, now, candidate_id),
        )
        return candidate_id

    cursor = conn.execute(
        f"""
        INSERT INTO {CANDIDATES_TABLE} (full_name, email, phone, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (clean_name, clean_email, clean_phone, now, now),
    )
    return int(cursor.lastrowid)


def init_db() -> None:
    """Create separate candidate, scheduling, answer, and session tables."""
    with _get_connection() as conn:
        _rename_legacy_tables(conn)
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {CANDIDATES_TABLE} (
                candidate_id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT,
                phone TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {INTERVIEW_ANSWERS_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER,
                candidate_name TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (candidate_id) REFERENCES {CANDIDATES_TABLE}(candidate_id)
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {INTERVIEW_SCHEDULES_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id INTEGER,
                candidate_name TEXT NOT NULL,
                candidate_email TEXT,
                scheduled_time TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (candidate_id) REFERENCES {CANDIDATES_TABLE}(candidate_id)
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {INTERVIEW_SESSIONS_TABLE} (
                session_id TEXT PRIMARY KEY,
                candidate_id INTEGER,
                candidate_name TEXT,
                status TEXT NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_successful_action TEXT,
                failure_reason TEXT,
                conversation_state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (candidate_id) REFERENCES {CANDIDATES_TABLE}(candidate_id)
            )
            """
        )
        _ensure_candidate_links(conn)
        _backfill_candidate_links(conn)
        conn.commit()


def record_interview_answer(candidate_name: str, question: str, answer: str) -> int:
    """Persist a candidate's screening answer and return the inserted row ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        candidate_id = _get_or_create_candidate(conn, candidate_name)
        cursor = conn.execute(
            f"""
            INSERT INTO {INTERVIEW_ANSWERS_TABLE}
                (candidate_id, candidate_name, question, answer, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (candidate_id, candidate_name, question, answer, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def schedule_follow_up_interview(
    candidate_name: str,
    scheduled_time: str,
    candidate_email: str = "",
    notes: str = "",
) -> int:
    """Persist a scheduled interview slot and return the inserted row ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        candidate_id = _get_or_create_candidate(conn, candidate_name, candidate_email)
        cursor = conn.execute(
            f"""
            INSERT INTO {INTERVIEW_SCHEDULES_TABLE}
                (candidate_id, candidate_name, candidate_email, scheduled_time, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (candidate_id, candidate_name, candidate_email, scheduled_time, notes, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def save_interview_session(
    session_id: str,
    status: str,
    retry_count: int,
    conversation_state: str,
    candidate_name: str = "",
    candidate_id: int | None = None,
    last_successful_action: str = "",
    failure_reason: str = "",
) -> None:
    """Save a resumable interview snapshot without storing audio data."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        if candidate_name and candidate_id is None:
            candidate_id = _get_or_create_candidate(conn, candidate_name)
        conn.execute(
            f"""
            INSERT INTO {INTERVIEW_SESSIONS_TABLE} (
                session_id, candidate_id, candidate_name, status, retry_count,
                last_successful_action, failure_reason, conversation_state,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                candidate_id = excluded.candidate_id,
                candidate_name = excluded.candidate_name,
                status = excluded.status,
                retry_count = excluded.retry_count,
                last_successful_action = excluded.last_successful_action,
                failure_reason = excluded.failure_reason,
                conversation_state = excluded.conversation_state,
                updated_at = excluded.updated_at
            """,
            (
                session_id,
                candidate_id,
                candidate_name,
                status,
                retry_count,
                last_successful_action,
                failure_reason,
                conversation_state,
                now,
                now,
            ),
        )
        conn.commit()


def load_interview_session(session_id: str) -> dict | None:
    """Load one saved interview session for the resume API."""
    with _get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT session_id, candidate_id, candidate_name, status, retry_count,
                   last_successful_action, failure_reason,
                   conversation_state, created_at, updated_at
            FROM {INTERVIEW_SESSIONS_TABLE}
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()
    return dict(row) if row else None


def update_interview_session_status(
    session_id: str, status: str, failure_reason: str = ""
) -> None:
    """Update the lifecycle status without replacing the saved checkpoint."""
    with _get_connection() as conn:
        conn.execute(
            f"""
            UPDATE {INTERVIEW_SESSIONS_TABLE}
            SET status = ?, failure_reason = ?, updated_at = ?
            WHERE session_id = ?
            """,
            (status, failure_reason, _utc_now(), session_id),
        )
