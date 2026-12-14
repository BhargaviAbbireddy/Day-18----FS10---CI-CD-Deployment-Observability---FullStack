"""Database engine, session lifecycle, and connectivity health check."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy ORM models."""


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Create and cache SQLAlchemy engine for the configured DATABASE_URL."""
    database_url = get_settings().database_url
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


def get_session_factory() -> sessionmaker[Session]:
    """Return a sessionmaker bound to the active engine."""
    return sessionmaker(bind=get_engine(), autoflush=False, autocommit=False)


def reset_db_cache() -> None:
    """Dispose cached engine (used in tests after switching DATABASE_URL)."""
    if get_engine.cache_info().currsize > 0:
        get_engine().dispose()
    get_engine.cache_clear()


def init_db() -> None:
    """Create database tables if they do not yet exist."""
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> tuple[bool, str]:
    """Verify the database responds to a lightweight SELECT 1 query."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:
        return False, f"error: {type(exc).__name__}"
