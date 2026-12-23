"""Users, profiles and daily targets (spec section 4). Behaviour is built in M2."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import (
    ACTIVITY_LEVELS,
    DIABETES_TYPES,
    GOALS,
    LANGUAGES,
    SEXES,
    TARGET_SOURCES,
    sql_in,
)
from app.db.base import Base, IdTimestampMixin


class User(IdTimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("phone IS NOT NULL OR email IS NOT NULL", name="ck_users_contact"),
        CheckConstraint(sql_in("language", LANGUAGES), name="ck_users_language"),
        CheckConstraint("calorie_period IN ('day', 'week')", name="ck_users_calorie_period"),
    )

    phone: Mapped[str | None] = mapped_column(String(20), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="en")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Ramadan mode (D6.6): on or off, and the Hijri year the user was last asked about it.
    ramadan_mode: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    ramadan_prompted_year: Mapped[int | None] = mapped_column(Integer)
    # The dashboard counts calories per day or per week (Monday to Sunday) (D9.4).
    calorie_period: Mapped[str] = mapped_column(
        String(8), nullable=False, default="day", server_default="day"
    )


class Profile(IdTimestampMixin, Base):
    __tablename__ = "profiles"
    __table_args__ = (
        CheckConstraint(sql_in("sex", SEXES), name="ck_profiles_sex"),
        CheckConstraint(sql_in("activity_level", ACTIVITY_LEVELS), name="ck_profiles_activity"),
        CheckConstraint(sql_in("diabetes_type", DIABETES_TYPES), name="ck_profiles_diabetes"),
        CheckConstraint(sql_in("goal", GOALS), name="ck_profiles_goal"),
        CheckConstraint("birth_year BETWEEN 1900 AND 2100", name="ck_profiles_birth_year"),
        CheckConstraint("height_cm BETWEEN 50 AND 250", name="ck_profiles_height"),
        CheckConstraint("weight_kg BETWEEN 20 AND 350", name="ck_profiles_weight"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    birth_year: Mapped[int] = mapped_column(Integer, nullable=False)
    sex: Mapped[str] = mapped_column(String(8), nullable=False)
    height_cm: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    weight_kg: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    activity_level: Mapped[str] = mapped_column(String(16), nullable=False)
    diabetes_type: Mapped[str] = mapped_column(String(16), nullable=False)
    goal: Mapped[str] = mapped_column(String(16), nullable=False)
    uses_insulin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_pregnant: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Target(IdTimestampMixin, Base):
    """Daily targets. `clinician_fields` names the fields a clinician set; those win (section 7)."""

    __tablename__ = "targets"
    __table_args__ = (CheckConstraint(sql_in("source", TARGET_SOURCES), name="ck_targets_source"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    kcal_day: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    carbs_g_day: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    sugar_g_day: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fat_g_day: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    fiber_g_day: Mapped[Decimal] = mapped_column(Numeric(6, 1), nullable=False)
    sodium_mg_day: Mapped[Decimal] = mapped_column(Numeric(7, 1), nullable=False)
    carbs_g_meal_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 1))
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="calculated")
    clinician_fields: Mapped[list[str]] = mapped_column(
        ARRAY(String(32)), nullable=False, default=list
    )
