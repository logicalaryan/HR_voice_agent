import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", Path(__file__).parent / "hr_agent.db"))


def _get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create SQLite tables for candidate answers and scheduled interviews."""
    with _get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidate_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_name TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_name TEXT NOT NULL,
                candidate_email TEXT,
                scheduled_time TEXT NOT NULL,
                notes TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_candidate_answer(candidate_name: str, question: str, answer: str) -> int:
    """Persist a candidate's screening answer and return the inserted row ID."""
    now = datetime.now(timezone.utc).isoformat()
    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO candidate_answers (candidate_name, question, answer, created_at)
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
            """
            INSERT INTO interviews (candidate_name, candidate_email, scheduled_time, notes, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (candidate_name, candidate_email, scheduled_time, notes, now),
        )
        conn.commit()
        return int(cursor.lastrowid)
