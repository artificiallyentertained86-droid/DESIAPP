"""Baseline: database extensions needed by later milestones.

pg_trgm enables fuzzy food-name search across English, Urdu and Roman Urdu (M1).

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-18
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS pg_trgm")
