"""Scans, scan items, meal logs and daily summaries (spec section 4).

Behaviour is built in M3 and M4.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import FAT_LEVELS, MEAL_TYPES, SCAN_STATUSES, VERDICTS, sql_in
from app.db.base import Base, IdTimestampMixin


class Scan(IdTimestampMixin, Base):
    __tablename__ = "scans"
    __table_args__ = (
        CheckConstraint(sql_in("meal_type", MEAL_TYPES), name="ck_scans_meal_type"),
        CheckConstraint(sql_in("status", SCAN_STATUSES), name="ck_scans_status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_url: Mapped[str | None] = mapped_column(Text)
    # A reported photo is kept past the 30-day deletion until reviewed, 90 days at most (D8.12).
    keep_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    meal_type: Mapped[str] = mapped_column(String(16), nullable=False)
    model_name: Mapped[str | None] = mapped_column(String(100))
    raw_model_json: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    not_food: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    error_code: Mapped[str | None] = mapped_column(String(48))

    items: Mapped[list["ScanItem"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan", order_by="ScanItem.position"
    )


class ScanItem(IdTimestampMixin, Base):
    __tablename__ = "scan_items"
    __table_args__ = (
        CheckConstraint(
            "fat_level IS NULL OR " + sql_in("fat_level", FAT_LEVELS), name="ck_scan_items_fat"
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_scan_items_confidence"
        ),
    )

    scan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Null only while an unknown item is waiting to be mapped to a fallback row.
    food_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="RESTRICT")
    )
    detected_name: Mapped[str | None] = mapped_column(String(120))
    grams: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    fat_level: Mapped[str | None] = mapped_column(String(8))
    flagged: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    portion_unit: Mapped[str | None] = mapped_column(String(32))
    portion_count: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    is_unknown: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    flag_reasons: Mapped[list | None] = mapped_column(JSONB)

    scan: Mapped[Scan] = relationship(back_populates="items")
    food: Mapped["Food | None"] = relationship()  # noqa: F821


class MealLog(IdTimestampMixin, Base):
    __tablename__ = "meal_logs"
    __table_args__ = (
        CheckConstraint(sql_in("meal_type", MEAL_TYPES), name="ck_meal_logs_meal_type"),
        CheckConstraint(sql_in("verdict", VERDICTS), name="ck_meal_logs_verdict"),
        Index(
            "uq_meal_logs_user_client_ref",
            "user_id",
            "client_ref",
            unique=True,
            postgresql_where=text("client_ref IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scans.id", ondelete="SET NULL")
    )
    meal_type: Mapped[str] = mapped_column(String(16), nullable=False)
    kcal: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    sugar_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fiber_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False, default=0)
    sodium_mg: Mapped[Decimal] = mapped_column(Numeric(8, 1), nullable=False, default=0)
    verdict: Mapped[str] = mapped_column(String(8), nullable=False)
    # Reasons and notes are stored as codes and numbers, and worded on reading (D3.7).
    reasons_json: Mapped[list | None] = mapped_column(JSONB)
    notes_json: Mapped[list | None] = mapped_column(JSONB)
    swap_id: Mapped[str | None] = mapped_column(String(64))
    is_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    judged_kcal: Mapped[Decimal | None] = mapped_column(Numeric(7, 1))
    judged_carbs_g: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    rules_version: Mapped[str] = mapped_column(String(32), nullable=False)
    logged_on: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    # The app's own id for a meal sent from its offline queue: a repeat is not saved twice (D7.10).
    client_ref: Mapped[str | None] = mapped_column(String(64))

    items: Mapped[list["MealLogItem"]] = relationship(
        back_populates="meal_log", cascade="all, delete-orphan", order_by="MealLogItem.position"
    )


class MealLogItem(IdTimestampMixin, Base):
    """One food in a logged meal, with its nutrients copied at logging time (D3.12)."""

    __tablename__ = "meal_log_items"
    __table_args__ = (
        CheckConstraint(
            "fat_level IS NULL OR " + sql_in("fat_level", FAT_LEVELS), name="ck_meal_log_items_fat"
        ),
        CheckConstraint("grams > 0 AND grams <= 2000", name="ck_meal_log_items_grams"),
    )

    meal_log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meal_logs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grams: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    portion_unit: Mapped[str | None] = mapped_column(String(32))
    portion_count: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fat_level: Mapped[str | None] = mapped_column(String(8))
    uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    kcal: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    sugar_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fiber_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    protein_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fat_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    sodium_mg: Mapped[Decimal] = mapped_column(Numeric(8, 1), nullable=False)

    meal_log: Mapped[MealLog] = relationship(back_populates="items")
    food: Mapped["Food"] = relationship()  # noqa: F821


class DailySummary(IdTimestampMixin, Base):
    __tablename__ = "daily_summaries"
    __table_args__ = (UniqueConstraint("user_id", "date", name="uq_daily_summaries_user_date"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[date] = mapped_column(Date, nullable=False)
    kcal: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False, default=0)
    carbs_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False, default=0)
    sugar_g: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False, default=0)
    meals_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    green_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    yellow_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    red_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
