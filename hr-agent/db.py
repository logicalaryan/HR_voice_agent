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
CANDIDATE_ANSWERS_TABLE = "candidate_screening_answers"
SCHEDULED_INTERVIEWS_TABLE = "scheduled_interviews"
INTERVIEW_SESSIONS_TABLE = "interview_session_states"


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _rename_legacy_tables(conn: sqlite3.Connection) -> None:
    """Rename the original generic tables without deleting existing records."""
    legacy_table_names = {
        "candidate_answers": CANDIDATE_ANSWERS_TABLE,
        "interviews": SCHEDULED_INTERVIEWS_TABLE,
        "interview_sessions": INTERVIEW_SESSIONS_TABLE,
    }
    for old_name, new_name in legacy_table_names.items():
        if _table_exists(conn, old_name) and not _table_exists(conn, new_name):
            conn.execute(f'ALTER TABLE "{old_name}" RENAME TO "{new_name}"')


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create clear SQLite tables for answers, scheduled interviews, and sessions."""
    with _get_connection() as conn:
        _rename_legacy_tables(conn)
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {CANDIDATE_ANSWERS_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_name TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {SCHEDULED_INTERVIEWS_TABLE} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_name TEXT NOT NULL,
                candidate_email TEXT,
                scheduled_time TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {INTERVIEW_SESSIONS_TABLE} (
                session_id TEXT PRIMARY KEY,
                candidate_name TEXT,
                status TEXT NOT NULL,
                retry_count INTEGER NOT NULL DEFAULT 0,
                last_successful_action TEXT,
                failure_reason TEXT,
                conversation_state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_candidate_answer(candidate_name: str, question: str, answer: str) -> int:
    """Persist a candidate's screening answer and return the inserted row ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        cursor = conn.execute(
            f"""
            INSERT INTO {CANDIDATE_ANSWERS_TABLE} (candidate_name, question, answer, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (candidate_name, question, answer, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def schedule_interview(
    candidate_name: str,
    scheduled_time: str,
    candidate_email: str = "",
    notes: str = "",
) -> int:
    """Persist a scheduled interview slot and return the inserted row ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        cursor = conn.execute(
            f"""
            INSERT INTO {SCHEDULED_INTERVIEWS_TABLE} (candidate_name, candidate_email, scheduled_time, notes, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (candidate_name, candidate_email, scheduled_time, notes, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def save_interview_session(
    session_id: str,
    status: str,
    retry_count: int,
    conversation_state: str,
    candidate_name: str = "",
    last_successful_action: str = "",
    failure_reason: str = "",
) -> None:
    """Save a resumable interview snapshot without storing audio data."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        conn.execute(
            f"""
            INSERT INTO {INTERVIEW_SESSIONS_TABLE} (
                session_id, candidate_name, status, retry_count,
                last_successful_action, failure_reason, conversation_state,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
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
            SELECT session_id, candidate_name, status, retry_count,
                   last_successful_action, failure_reason,
                   conversation_state, created_at, updated_at
            FROM {INTERVIEW_SESSIONS_TABLE}
            WHERE session_id = ?
            """,
            (session_id,),
        ).fetchone()
    return dict(row) if row else None
