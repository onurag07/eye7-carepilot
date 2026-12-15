"""SQLAlchemy 2.0 + psycopg_pool connection management (local Docker & Neon SSL)."""

from __future__ import annotations

import logging
from typing import Generator, Optional

from psycopg_pool import ConnectionPool
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base for all Eye7 CarePilot ORM models."""


def normalize_sqlalchemy_url(url: str) -> str:
    """Convert postgresql:// URL to postgresql+psycopg:// for SQLAlchemy 2.0."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def normalize_psycopg_url(url: str) -> str:
    """Return raw postgresql:// DSN suitable for psycopg_pool / PostgresSaver."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    if "+psycopg" in url:
        url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    return url


settings = get_settings()
SQLALCHEMY_DATABASE_URL = normalize_sqlalchemy_url(settings.DATABASE_URL)
PSYCOPG_DATABASE_URL = normalize_psycopg_url(settings.DATABASE_URL)

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

_pg_pool: Optional[ConnectionPool] = None


def get_pg_pool() -> Optional[ConnectionPool]:
    """Lazily initialize psycopg_pool.ConnectionPool with autocommit=True for PostgresSaver."""
    global _pg_pool
    if _pg_pool is not None:
        return _pg_pool
    if not PSYCOPG_DATABASE_URL.startswith("postgresql://"):
        return None
    try:
        pool = ConnectionPool(
            conninfo=PSYCOPG_DATABASE_URL,
            min_size=1,
            max_size=10,
            open=True,
            kwargs={"autocommit": True, "prepare_threshold": 0},
        )
        _pg_pool = pool
        return _pg_pool
    except Exception as exc:
        logger.warning("Could not initialize psycopg ConnectionPool: %s", exc)
        return None


def close_pg_pool() -> None:
    """Close psycopg pool on shutdown."""
    global _pg_pool
    if _pg_pool is not None:
        _pg_pool.close()
        _pg_pool = None


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create all ORM tables if they do not exist."""
    from app.db import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
