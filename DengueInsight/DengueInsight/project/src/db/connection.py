"""Database connection helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from src.config import DB_PATH


def get_sqlite_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Return a SQLite connection for the configured database file."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=60)
    connection.execute("PRAGMA busy_timeout = 60000")
    return connection
