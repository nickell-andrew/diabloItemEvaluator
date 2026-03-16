"""SQLite connection factory with WAL mode."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from d2eval.db.schema import SCHEMA_SQL


def get_connection(db_path: Path, init_schema: bool = True) -> sqlite3.Connection:
    """Create a SQLite connection with WAL mode and FTS5 support."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA cache_size=-8000")

    if init_schema:
        conn.executescript(SCHEMA_SQL)

    return conn
