"""
Database reset script for Mowsis Deep Research Agent (W3-2).

Usage:
    python scripts/reset_db.py [--include-checkpoints]

Actions performed:
1. Connects to PostgreSQL using `app.config.settings.postgres_dsn`.
2. Drops all application tables in public schema in reverse dependency order.
3. If `--include-checkpoints` is set, also drops checkpoint tables.
4. Executes `alembic upgrade head` to recreate all 6 spec tables with indexes.
5. Calls `setup_checkpointer()` to ensure LangGraph checkpointing tables exist.
6. Prints the final list of tables in PostgreSQL.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Ensure backend/ is importable
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import psycopg  # noqa: E402
from alembic.config import Config  # noqa: E402

from alembic import command  # noqa: E402
from app.config import settings  # noqa: E402
from app.db.session import setup_checkpointer  # noqa: E402

APP_TABLES = [
    "source_feedback",
    "sources",
    "final_reports",
    "user_preferences",
    "research_sessions",
    "users",
    "alembic_version",
]

CHECKPOINT_TABLES = [
    "checkpoint_writes",
    "checkpoint_blobs",
    "checkpoints",
]


def drop_tables(include_checkpoints: bool = False) -> list[str]:
    """Drop specified tables if they exist."""
    dropped: list[str] = []
    tables_to_drop = list(APP_TABLES)
    if include_checkpoints:
        tables_to_drop = CHECKPOINT_TABLES + tables_to_drop

    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            for table in tables_to_drop:
                cur.execute(f"DROP TABLE IF EXISTS {table} CASCADE;")
                dropped.append(table)
    return dropped


def run_alembic_upgrade() -> None:
    """Run alembic upgrade head using alembic.ini."""
    alembic_cfg_path = _BACKEND_DIR / "alembic.ini"
    alembic_cfg = Config(str(alembic_cfg_path))
    alembic_cfg.set_main_option("script_location", str(_BACKEND_DIR / "alembic"))
    command.upgrade(alembic_cfg, "head")


def list_existing_tables() -> list[str]:
    """Query information_schema for public tables."""
    with psycopg.connect(settings.postgres_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' ORDER BY table_name;"
            )
            return [r[0] for r in cur.fetchall()]


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset Mowsis PostgreSQL database.")
    parser.add_argument(
        "--include-checkpoints",
        action="store_true",
        help="Also drop and recreate LangGraph checkpoint tables",
    )
    args = parser.parse_args()

    print(f"[*] Resetting database on {settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}...")
    dropped = drop_tables(include_checkpoints=args.include_checkpoints)
    print(f"    Dropped {len(dropped)} table(s)")

    print("[*] Running Alembic migrations...")
    run_alembic_upgrade()
    print("    Alembic upgrade head completed successfully.")

    print("[*] Setting up LangGraph checkpoints...")
    setup_checkpointer()
    print("    Checkpointer tables verified.")

    tables = list_existing_tables()
    print(f"[OK] Database reset complete. Active public tables ({len(tables)}):")
    for t in tables:
        print(f"   - {t}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
