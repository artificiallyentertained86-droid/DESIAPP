"""Foods, their names and aliases in three languages, and portions in local units.

Spec sections 4 and 5.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import FOOD_CATEGORIES, LANGUAGES, sql_in
from app.db.base import Base, IdTimestampMixin

# Nutrition per 100 g as eaten; numbers, never text (section 4).
Per100 = Numeric(7, 2)


class Food(IdTimestampMixin, Base):
    __tablename__ = "foods"
    __table_args__ = (
        CheckConstraint(sql_in("category", FOOD_CATEGORIES), name="ck_foods_category"),
        CheckConstraint("sugar_100g <= carbs_100g", name="ck_foods_sugar_within_carbs"),
        CheckConstraint("gi IS NULL OR gi BETWEEN 1 AND 110", name="ck_foods_gi_range"),
    )

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name_en: Mapped[str] = mapped_column(String(120), nullable=False)
    name_ur: Mapped[str] = mapped_column(String(120), nullable=False)
    name_roman: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    kcal_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    carbs_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    sugar_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    fiber_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    protein_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    fat_100g: Mapped[Decimal] = mapped_column(Per100, nullable=False)
    sodium_mg_100g: Mapped[Decimal] = mapped_column(Numeric(8, 1), nullable=False)
    gi: Mapped[int | None] = mapped_column(Integer)

    fat_adjustable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_source: Mapped[str] = mapped_column(Text, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    # Set by the admin page (D7.12, D7.13): who verified it, and protection from re-seeding.
    verified_by: Mapped[str | None] = mapped_column(String(80))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edited_in_admin: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # "My foods" (D9.1): a food a user typed in with their own values. Only its owner sees it;
    # the vision model, the seed importer and the admin food list use shared foods only.
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    shared_with_dietitian: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    shared_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shared_review_note: Mapped[str | None] = mapped_column(Text)

    aliases: Mapped[list["FoodAlias"]] = relationship(
        back_populates="food", cascade="all, delete-orphan"
    )
    portions: Mapped[list["FoodPortion"]] = relationship(
        back_populates="food", cascade="all, delete-orphan", order_by="FoodPortion.grams"
    )


class FoodAlias(IdTimestampMixin, Base):
    """Every name and alias of a food, with a normalised form used for search."""

    __tablename__ = "food_aliases"
    __table_args__ = (
        CheckConstraint(sql_in("language", LANGUAGES), name="ck_food_aliases_language"),
        UniqueConstraint("food_id", "alias_norm", name="uq_food_aliases_food_norm"),
        Index("ix_food_aliases_alias_norm", "alias_norm"),
        Index(
            "ix_food_aliases_alias_norm_trgm",
            "alias_norm",
            postgresql_using="gin",
            postgresql_ops={"alias_norm": "gin_trgm_ops"},
        ),
    )

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    alias: Mapped[str] = mapped_column(String(120), nullable=False)
    alias_norm: Mapped[str] = mapped_column(String(120), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False)

    food: Mapped[Food] = relationship(back_populates="aliases")


class FoodPortion(IdTimestampMixin, Base):
    """A portion in a local unit (1 roti, 1 katori, 1 plate) and its weight in grams."""

    __tablename__ = "food_portions"
    __table_args__ = (
        UniqueConstraint("food_id", "unit", name="uq_food_portions_food_unit"),
        CheckConstraint("grams > 0 AND grams <= 2000", name="ck_food_portions_grams"),
        Index(
            "uq_food_portions_one_default",
            "food_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False, index=True
    )
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    label_en: Mapped[str] = mapped_column(String(80), nullable=False)
    label_ur: Mapped[str] = mapped_column(String(80), nullable=False)
    label_roman: Mapped[str] = mapped_column(String(80), nullable=False)
    grams: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    food: Mapped[Food] = relationship(back_populates="portions")
