"""
Database session management, connection pooling, and checkpointer setup.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

# On Windows, psycopg async requires WindowsSelectorEventLoopPolicy
if sys.platform == "win32":
    import asyncio

    if not isinstance(asyncio.get_event_loop_policy(), asyncio.WindowsSelectorEventLoopPolicy):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


def _build_sync_dsn(dsn: str) -> str:
    """Ensure standard postgresql:// scheme for psycopg sync driver."""
    if dsn.startswith("postgresql+psycopg://"):
        return dsn
    return dsn.replace("postgresql://", "postgresql+psycopg://", 1)


def _build_async_dsn(dsn: str) -> str:
    """Ensure async postgresql+psycopg_async:// scheme for async SQLAlchemy."""
    if dsn.startswith("postgresql+psycopg_async://"):
        return dsn
    return dsn.replace("postgresql://", "postgresql+psycopg://", 1)


# Synchronous engine for Alembic and script tasks
sync_engine = create_engine(
    _build_sync_dsn(settings.postgres_dsn),
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
SyncSessionLocal = sessionmaker(bind=sync_engine, autoflush=False, autocommit=False)


@contextmanager
def get_sync_db() -> Iterator[Session]:
    """Provide a transactional synchronous database session."""
    db = SyncSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def setup_checkpointer() -> None:
    """
    Initialize LangGraph checkpointing tables in PostgreSQL using PostgresSaver.setup().
    Safe to run repeatedly (creates tables IF NOT EXISTS).
    """
    with PostgresSaver.from_conn_string(settings.postgres_dsn) as checkpointer:
        checkpointer.setup()
