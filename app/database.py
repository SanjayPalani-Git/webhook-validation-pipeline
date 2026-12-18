"""SQLite database setup and helper functions for storing valid and rejected webhook events."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from app.config import DATABASE_PATH


def utc_now_iso() -> str:
    """Return the current UTC timestamp formatted as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_db_connection(db_path: Path = DATABASE_PATH) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection, commit on success, roll back on error, and always close."""
    # Ensure the parent directory (e.g. `data/`) exists before connecting
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path), timeout=10.0)
    # Return rows as dict-like sqlite3.Row objects so columns can be accessed by name
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DATABASE_PATH) -> None:
    """Create the `valid_events` and `rejected_events` tables if they do not exist."""
    with get_db_connection(db_path) as conn:
        # WAL mode allows safe concurrent reads (e.g. Streamlit dashboard) while FastAPI writes
        conn.execute("PRAGMA journal_mode=WAL;")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS valid_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_timestamp TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                received_at TEXT NOT NULL
            );
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rejected_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT,
                source TEXT,
                raw_payload TEXT NOT NULL,
                failure_reason TEXT NOT NULL,
                rejected_at TEXT NOT NULL
            );
            """
        )


def event_exists(event_id: str, db_path: Path = DATABASE_PATH) -> bool:
    """Return True if a valid event with this `event_id` has already been stored."""
    with get_db_connection(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM valid_events WHERE event_id = ? LIMIT 1;",
            (event_id,),
        ).fetchone()
    return row is not None


def insert_valid_event(
    *,
    event_id: str,
    source: str,
    event_type: str,
    event_timestamp: str,
    payload: dict[str, Any],
    db_path: Path = DATABASE_PATH,
) -> int:
    """Insert a validated webhook event into `valid_events` and return its row ID."""
    received_at = utc_now_iso()
    payload_json = json.dumps(payload, ensure_ascii=False)

    with get_db_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO valid_events (
                event_id, source, event_type, event_timestamp, payload_json, received_at
            )
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (event_id, source, event_type, event_timestamp, payload_json, received_at),
        )
        return int(cursor.lastrowid)


def insert_rejected_event(
    *,
    raw_payload: str,
    failure_reason: str,
    event_id: str | None = None,
    source: str | None = None,
    db_path: Path = DATABASE_PATH,
) -> int:
    """Isolate a malformed or invalid payload into `rejected_events` and return its row ID."""
    rejected_at = utc_now_iso()

    with get_db_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO rejected_events (
                event_id, source, raw_payload, failure_reason, rejected_at
            )
            VALUES (?, ?, ?, ?, ?);
            """,
            (event_id, source, raw_payload, failure_reason, rejected_at),
        )
        return int(cursor.lastrowid)


def fetch_valid_events(
    limit: int = 100,
    db_path: Path = DATABASE_PATH,
) -> list[dict[str, Any]]:
    """Fetch the most recent valid events from SQLite with decoded JSON payloads."""
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, event_id, source, event_type, event_timestamp, payload_json, received_at
            FROM valid_events
            ORDER BY id DESC
            LIMIT ?;
            """,
            (limit,),
        ).fetchall()

    results: list[dict[str, Any]] = []
    for row in rows:
        results.append(
            {
                "id": row["id"],
                "event_id": row["event_id"],
                "source": row["source"],
                "event_type": row["event_type"],
                "timestamp": row["event_timestamp"],
                "payload": json.loads(row["payload_json"]),
                "received_at": row["received_at"],
            }
        )
    return results


def fetch_rejected_events(
    limit: int = 100,
    db_path: Path = DATABASE_PATH,
) -> list[dict[str, Any]]:
    """Fetch the most recent rejected events from SQLite."""
    with get_db_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, event_id, source, raw_payload, failure_reason, rejected_at
            FROM rejected_events
            ORDER BY id DESC
            LIMIT ?;
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def get_event_counts(db_path: Path = DATABASE_PATH) -> dict[str, int]:
    """Return total row counts for `valid_events` and `rejected_events`."""
    with get_db_connection(db_path) as conn:
        valid_count = conn.execute("SELECT COUNT(*) FROM valid_events;").fetchone()[0]
        rejected_count = conn.execute("SELECT COUNT(*) FROM rejected_events;").fetchone()[0]

    return {
        "valid_events": int(valid_count),
        "rejected_events": int(rejected_count),
    }
