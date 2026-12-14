"""Application configuration and strict startup validation."""

from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConfigValidationError(RuntimeError):
    """Raised when required environment configuration is missing or invalid."""


class Settings(BaseSettings):
    """Environment-driven application configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="fs-ticket-service")
    app_version: str = Field(default="1.8.0")
    database_url: str = Field(..., min_length=1)
    secret_key: str = Field(..., min_length=16)
    llm_provider: str = Field(default="mock-safe")
    llm_model: str = Field(default="gpt-4o-mini")
    llm_api_key: str = Field(default="")
    llm_timeout_seconds: float = Field(default=5.0, gt=0.0)
    otel_service_name: str = Field(default="fs-ticket-service")
    log_level: str = Field(default="INFO")


def validate_startup_config() -> Settings:
    """Validate required environment variables on startup and fail fast if invalid."""
    try:
        settings = Settings()
    except ValidationError as exc:
        missing = [".".join(str(part) for part in err["loc"]) for err in exc.errors()]
        raise ConfigValidationError(
            f"Missing or invalid required environment variable(s): {', '.join(missing)}. "
            "Check .env.example or your secret manager."
        ) from exc

    if settings.app_env == "production" and "replace-with" in settings.secret_key:
        raise ConfigValidationError("Production SECRET_KEY must not use placeholder text.")
    if settings.llm_provider == "openai" and not settings.llm_api_key:
        raise ConfigValidationError("LLM_API_KEY is required when LLM_PROVIDER=openai.")
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return validate_startup_config()


def reset_settings_cache() -> None:
    """Clear settings cache (useful in tests when env vars change)."""
    get_settings.cache_clear()


def redacted_env_summary() -> dict[str, str]:
    """Return non-sensitive environment summary safe for diagnostics and logs."""
    settings = get_settings()
    db_scheme = settings.database_url.split("://", maxsplit=1)[0]
    llm_key_set = bool(settings.llm_api_key or os.getenv("LLM_API_KEY"))
    return {
        "app_env": settings.app_env,
        "app_version": settings.app_version,
        "database_backend": db_scheme,
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "llm_api_key_configured": "yes" if llm_key_set else "no",
        "secret_key_configured": "yes",
        "otel_service_name": settings.otel_service_name,
    }
