"""Pytest fixtures providing isolated configuration, database, and TestClient."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import reset_settings_cache
from app.database import reset_db_cache
from app.observability import RECENT_LOGS, SPAN_COLLECTOR


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "test_tickets.db"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("SECRET_KEY", "test-only-secret-key-at-least-32-chars")
    monkeypatch.setenv("LLM_PROVIDER", "mock-safe")
    monkeypatch.setenv("LLM_MODEL", "gpt-4o-mini")
    monkeypatch.setenv("OTEL_SERVICE_NAME", "fs-ticket-service-test")

    reset_settings_cache()
    reset_db_cache()
    SPAN_COLLECTOR.clear()
    RECENT_LOGS.clear()

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    reset_db_cache()
    reset_settings_cache()
