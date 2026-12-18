"""Migrations run cleanly up, down and up again, and match the models exactly."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from app.db.base import Base
from tests.conftest import TEST_DATABASE_URL, alembic_config

SECTION_4_TABLES = {
    "users",
    "profiles",
    "targets",
    "foods",
    "food_aliases",
    "food_portions",
    "scans",
    "scan_items",
    "meal_logs",
    "daily_summaries",
}


def _has_trgm(engine) -> bool:
    with engine.connect() as conn:
        found = conn.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm'"))
        return found.scalar() == 1


def test_migrations_upgrade_downgrade_upgrade():
    cfg = alembic_config()
    engine = create_engine(TEST_DATABASE_URL)
    try:
        command.downgrade(cfg, "base")
        assert not _has_trgm(engine)
        assert not SECTION_4_TABLES & set(inspect(engine).get_table_names())

        command.upgrade(cfg, "head")
        assert _has_trgm(engine)
        assert SECTION_4_TABLES <= set(inspect(engine).get_table_names())

        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        assert SECTION_4_TABLES <= set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_models_match_migrations():
    """A model change without a migration fails here (run: alembic revision --autogenerate)."""
    command.upgrade(alembic_config(), "head")
    engine = create_engine(TEST_DATABASE_URL)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        assert diff == [], f"Models and migrations differ: {diff}"
    finally:
        engine.dispose()
