"""
Alembic migration environment configured for Mowsis Deep Research Agent.
"""

from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context

# Ensure backend root is on sys.path
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import app.db.models  # noqa: F401, E402 (ensures models are registered with Base.metadata)
from app.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import _build_sync_dsn, sync_engine  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables managed by LangGraph PostgresSaver (do not drop or modify in Alembic)
CHECKPOINTER_TABLE_PREFIXES = ("checkpoint",)


def include_name(name: str | None, type_: str, parent_names: dict) -> bool:
    """Filter out PostgresSaver checkpoint tables from alembic autogenerate."""
    if type_ == "table" and name:
        for prefix in CHECKPOINTER_TABLE_PREFIXES:
            if name.startswith(prefix):
                return False
    return True


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _build_sync_dsn(settings.postgres_dsn)
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_name=include_name,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using the sync_engine from app.db.session."""
    with sync_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=include_name,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
