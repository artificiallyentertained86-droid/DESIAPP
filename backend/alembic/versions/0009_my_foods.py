"""My foods (owner on foods, shared with the dietitian) and the calorie period setting (M9)

Revision ID: 0009_my_foods
Revises: 0008_reports
Create Date: 2026-12-23 12:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_my_foods"
down_revision: str | None = "0008_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("foods", sa.Column("owner_id", sa.UUID(), nullable=True))
    op.add_column(
        "foods",
        sa.Column("shared_with_dietitian", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "foods", sa.Column("shared_reviewed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("foods", sa.Column("shared_review_note", sa.Text(), nullable=True))
    op.create_index(op.f("ix_foods_owner_id"), "foods", ["owner_id"], unique=False)
    op.create_foreign_key(
        "fk_foods_owner_id_users", "foods", "users", ["owner_id"], ["id"], ondelete="CASCADE"
    )
    op.add_column(
        "users",
        sa.Column("calorie_period", sa.String(length=8), server_default="day", nullable=False),
    )
    op.create_check_constraint(
        "ck_users_calorie_period", "users", "calorie_period IN ('day', 'week')"
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_calorie_period", "users", type_="check")
    op.drop_column("users", "calorie_period")
    op.drop_constraint("fk_foods_owner_id_users", "foods", type_="foreignkey")
    op.drop_index(op.f("ix_foods_owner_id"), table_name="foods")
    op.drop_column("foods", "shared_review_note")
    op.drop_column("foods", "shared_reviewed_at")
    op.drop_column("foods", "shared_with_dietitian")
    op.drop_column("foods", "owner_id")
