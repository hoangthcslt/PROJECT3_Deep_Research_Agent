"""
Integration test for PostgreSQL connection, Alembic migrations, and PostgresSaver checkpointer (W3-2).
Requires live PostgreSQL running (e.g. via Docker: docker compose up -d postgres).
Run manually: pytest -m integration
"""

from __future__ import annotations

import psycopg
import pytest
from sqlalchemy import select

from app.config import settings
from app.db.enums import SessionStatus
from app.db.models import ResearchSession
from app.db.session import SyncSessionLocal, setup_checkpointer


@pytest.mark.integration
def test_postgres_connection_and_table_existence() -> None:
    """Verify live PostgreSQL has all required application tables."""
    expected_tables = {
        "users",
        "user_preferences",
        "research_sessions",
        "sources",
        "source_feedback",
        "final_reports",
        "alembic_version",
    }
    with psycopg.connect(settings.postgres_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';"
            )
            tables = {r[0] for r in cur.fetchall()}
    assert expected_tables.issubset(tables)


@pytest.mark.integration
def test_postgres_crud_with_sqlalchemy() -> None:
    """Verify write, commit, read, and delete on live PostgreSQL."""
    session_id: str | None = None
    with SyncSessionLocal() as db:
        session_obj = ResearchSession(
            user_query="Live PostgreSQL test query",
            depth_level="standard",
            status=SessionStatus.INITIALIZED,
            loop_count=0,
            tokens_used=50,
        )
        db.add(session_obj)
        db.commit()
        session_id = session_obj.session_id

    assert session_id is not None
    with SyncSessionLocal() as db:
        fetched = db.scalar(select(ResearchSession).where(ResearchSession.session_id == session_id))
        assert fetched is not None
        assert fetched.user_query == "Live PostgreSQL test query"
        db.delete(fetched)
        db.commit()


@pytest.mark.integration
def test_checkpointer_setup_idempotent() -> None:
    """Verify setup_checkpointer can be called repeatedly without error."""
    setup_checkpointer()
    setup_checkpointer()
