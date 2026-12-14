"""Tests for startup configuration validation, secrets redaction, and /health endpoint."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigValidationError, reset_settings_cache, validate_startup_config


def test_startup_fails_fast_when_secret_key_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing SECRET_KEY must raise ConfigValidationError at startup before serving traffic."""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./tmp.db")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    reset_settings_cache()

    with pytest.raises(ConfigValidationError, match="secret_key"):
        validate_startup_config()


def test_startup_rejects_short_or_placeholder_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production startup must fail if SECRET_KEY is too short or uses placeholder text."""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./tmp.db")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "replace-with-strong-32-char-secret")
    reset_settings_cache()

    with pytest.raises(ConfigValidationError, match="placeholder"):
        validate_startup_config()


def test_startup_requires_llm_key_for_openai_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenAI provider without LLM_API_KEY must fail startup validation."""
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./tmp.db")
    monkeypatch.setenv("SECRET_KEY", "valid-production-secret-key-123456")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "")
    reset_settings_cache()

    with pytest.raises(ConfigValidationError, match="LLM_API_KEY"):
        validate_startup_config()


def test_health_endpoint_healthy(client: TestClient) -> None:
    """GET /health returns 200 and reports healthy database & config checks."""
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["checks"] == {"database": "ok", "config": "ok"}


def test_health_endpoint_degraded_when_db_down(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /health returns 503 degraded if database connectivity check fails."""
    monkeypatch.setattr(
        "app.main.check_database_health", lambda: (False, "error: OperationalError")
    )
    res = client.get("/health")
    assert res.status_code == 503
    body = res.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"].startswith("error:")


def test_config_check_never_exposes_secrets(client: TestClient) -> None:
    """Redacted config check confirms configuration without returning raw secret values."""
    res = client.get("/api/config/check")
    assert res.status_code == 200
    text = res.text
    assert "test-only-secret-key" not in text
    assert res.json()["secret_key_configured"] == "yes"
