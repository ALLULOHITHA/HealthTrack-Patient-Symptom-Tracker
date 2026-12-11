"""Pytest fixtures providing isolated temporary SQLite databases and Flask test clients."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app import create_app


@pytest.fixture()
def db_path(tmp_path) -> str:
    """Return an isolated temporary SQLite database file path per test."""
    return str(tmp_path / "test_healthtrack.db")


@pytest.fixture()
def app(db_path: str):
    """Create a Flask application instance configured with an isolated temporary database."""
    application = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": db_path,
        }
    )
    yield application


@pytest.fixture()
def client(app):
    """Return a Flask test client bound to the isolated application."""
    return app.test_client()
