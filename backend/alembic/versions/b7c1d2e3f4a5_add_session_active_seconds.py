"""add research_sessions.active_seconds

Stores agent working seconds (HITL waits excluded) so the session timeout
survives a backend restart.

Revision ID: b7c1d2e3f4a5
Revises: 4271e8de0b34
Create Date: 2026-12-21 13:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: Union[str, Sequence[str], None] = "4271e8de0b34"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "research_sessions",
        sa.Column("active_seconds", sa.Float(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("research_sessions", "active_seconds")
