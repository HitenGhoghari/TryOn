"""
Tiny SQLite logger for Fitting Room.

What we store: time, how long it took, did it work, error type, seed.
What we do NOT store: photos, IP addresses, or the text the user typed.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "tryon.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tryon_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc        TEXT    NOT NULL,   -- ISO time, example: 2026-12-03T14:05:09+00:00
    status        TEXT    NOT NULL,   -- success | error | invalid | busy | rate_limited
    error_type    TEXT,               -- gpu_quota | busy | timeout | model_error | ...
    duration_sec  REAL,               -- how long the request took
    seed          INTEGER,
    has_description INTEGER           -- 1 if the user typed a description, else 0
);
"""


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(DB_PATH, timeout=5)


def init_db() -> None:
    with _connect() as conn:
        conn.execute(SCHEMA)


def log_try(status, error_type=None, duration_sec=None, seed=None, has_description=0) -> None:
    """Save one row. Logging must never break the app, so errors are swallowed."""
    try:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO tryon_log (ts_utc, status, error_type, duration_sec, seed, has_description) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    status,
                    error_type,
                    None if duration_sec is None else round(float(duration_sec), 2),
                    seed,
                    int(bool(has_description)),
                ),
            )
    except sqlite3.Error:
        pass
