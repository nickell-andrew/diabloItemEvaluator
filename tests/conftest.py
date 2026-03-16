"""Shared test fixtures."""

from __future__ import annotations

import gc
import os
import sqlite3
import sys
from pathlib import Path

import pytest

# Force offscreen rendering for CI / headless — must be set before any Qt import
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from d2eval.db.connection import get_connection


# ---------------------------------------------------------------------------
# QApplication fixture (session-scoped, prevents segfault on teardown)
# ---------------------------------------------------------------------------

_qapp_instance = None


@pytest.fixture(scope="session")
def qapp():
    """Provide a single QApplication for the entire test session.

    PySide6's offscreen backend segfaults (exit 139) if QApplication is
    garbage-collected before the process exits.  We keep a module-level
    reference and skip ``app.quit()`` to avoid the crash.
    """
    global _qapp_instance
    from PySide6.QtWidgets import QApplication

    _qapp_instance = QApplication.instance()
    if _qapp_instance is None:
        _qapp_instance = QApplication(sys.argv)
    yield _qapp_instance
    # Intentionally do NOT quit/del — prevents the SIGSEGV on exit.


def pytest_sessionfinish(session, exitstatus):
    """Force-exit before PySide6 atexit handlers trigger a segfault.

    The offscreen QPA backend in PySide6 frequently segfaults during
    interpreter shutdown.  All tests have already run and reported by
    this point, so ``os._exit`` is safe and preserves the real exit status.
    """
    if _qapp_instance is not None:
        os._exit(exitstatus)


@pytest.fixture
def tmp_db(tmp_path: Path) -> sqlite3.Connection:
    """Create a temporary database with schema initialized."""
    db_path = tmp_path / "test.db"
    conn = get_connection(db_path)
    return conn


@pytest.fixture
def seeded_db(tmp_path: Path) -> sqlite3.Connection:
    """Create a temporary database seeded with d2data."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from scripts.seed_db import seed_database

    db_path = tmp_path / "test_seeded.db"
    seed_database(db_path)
    conn = get_connection(db_path, init_schema=False)
    return conn
