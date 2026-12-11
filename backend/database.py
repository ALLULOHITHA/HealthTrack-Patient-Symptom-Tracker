"""SQLite database connection and schema management for HealthTrack."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from flask import current_app, g

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = str(BASE_DIR / "healthtrack.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS symptom_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL CHECK (length(trim(patient_id)) > 0),
    symptom_description TEXT NOT NULL CHECK (length(trim(symptom_description)) > 0),
    severity INTEGER NOT NULL CHECK (severity >= 1 AND severity <= 10),
    timestamp TEXT NOT NULL CHECK (length(trim(timestamp)) > 0),
    UNIQUE (patient_id, timestamp)
);

CREATE INDEX IF NOT EXISTS idx_symptom_logs_patient_timestamp
    ON symptom_logs (patient_id, timestamp, id);
"""


def get_db_path(explicit_path: Optional[str] = None) -> str:
    """Resolve the SQLite database file path from explicit arg, env, or default."""
    if explicit_path:
        return explicit_path
    return os.environ.get("HEALTHTRACK_DB_PATH", DEFAULT_DB_PATH)


def create_connection(db_path: str) -> sqlite3.Connection:
    """Create a configured SQLite connection for the given path."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str) -> None:
    """Initialize the database schema and indexes if they do not exist."""
    conn = create_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    """Return a request-scoped SQLite connection stored on Flask's g object."""
    if "db_conn" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        g.db_conn = create_connection(db_path)
    return g.db_conn


def close_db(_exception: Optional[BaseException] = None) -> None:
    """Close the request-scoped SQLite connection if present."""
    conn = g.pop("db_conn", None)
    if conn is not None:
        conn.close()
