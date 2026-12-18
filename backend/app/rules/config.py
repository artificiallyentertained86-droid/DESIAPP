"""Loads and checks config/rules.yaml.

The clinical numbers live there, not in code (spec section 1, rule 3).
"""

import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.core.constants import ACTIVITY_LEVELS, GOALS, MEAL_TYPES, SEXES

CLINICIAN_FIELDS = (
    "kcal_day",
    "carbs_g_day",
    "sugar_g_day",
    "fat_g_day",
    "fiber_g_day",
    "sodium_mg_day",
    "carbs_g_meal_max",
)


class TargetRules(BaseModel):
    activity_factors: dict[str, Decimal]
    goal_adjust_kcal: dict[str, Decimal]
    floor_kcal: dict[str, Decimal]
    carbs_pct_kcal: Decimal = Field(gt=0, lt=100)
    sugar_pct_kcal: Decimal = Field(ge=0, lt=100)
    fat_pct_kcal: Decimal = Field(gt=0, lt=100)
    fiber_g_per_1000_kcal: Decimal = Field(gt=0)
    sodium_mg_max: Decimal = Field(gt=0)

    @model_validator(mode="after")
    def _complete(self) -> "TargetRules":
        for name, mapping, keys in (
            ("activity_factors", self.activity_factors, ACTIVITY_LEVELS),
            ("goal_adjust_kcal", self.goal_adjust_kcal, GOALS),
            ("floor_kcal", self.floor_kcal, SEXES),
        ):
            missing = set(keys) - set(mapping)
            if missing:
                raise ValueError(f"targets.{name} is missing: {', '.join(sorted(missing))}")
        return self


class MealShares(BaseModel):
    normal: dict[Literal["breakfast", "lunch", "dinner", "snack"], Decimal]
    ramadan: dict[Literal["suhoor", "iftar", "night_snack"], Decimal]

    @model_validator(mode="after")
    def _sum_to_100(self) -> "MealShares":
        for name, shares in (("normal", self.normal), ("ramadan", self.ramadan)):
            if sum(shares.values()) != 100:
                raise ValueError(f"meal_shares.{name} must add up to 100")
        return self


class Eligibility(BaseModel):
    min_age: int = Field(ge=1)


class VerdictRules(BaseModel):
    meal_yellow_above_pct: Decimal = Field(gt=0)
    meal_red_above_pct: Decimal = Field(gt=0)
    day_red_above_pct: Decimal = Field(gt=0)
    sugar_categories: list[str]
    sugar_pct_of_meal_kcal: Decimal = Field(gt=0)
    sugar_red_above_pct: Decimal = Field(gt=0)
    uncertainty_multiplier: Decimal = Field(ge=1)
    low_confidence_below: Decimal = Field(ge=0, le=1)
    fibre_credit_min_g: Decimal = Field(ge=0)
    fibre_credit_pct: Decimal = Field(ge=0)
    hypo_help_carbs_below_g: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def _order(self) -> "VerdictRules":
        if self.meal_red_above_pct <= self.meal_yellow_above_pct:
            raise ValueError("verdict.meal_red_above_pct must be above meal_yellow_above_pct")
        if self.sugar_red_above_pct <= 100:
            raise ValueError("verdict.sugar_red_above_pct must be above 100")
        return self


class OilRules(BaseModel):
    fat_g_per_100g_change: dict[Literal["low", "medium", "high"], Decimal]

    @model_validator(mode="after")
    def _complete(self) -> "OilRules":
        if set(self.fat_g_per_100g_change) != {"low", "medium", "high"}:
            raise ValueError("oil.fat_g_per_100g_change needs low, medium and high")
        return self


class Rules(BaseModel):
    version: str = Field(min_length=1)
    status: Literal["draft", "approved"]
    eligibility: Eligibility
    targets: TargetRules
    clinician_ranges: dict[str, tuple[Decimal, Decimal]]
    meal_shares: MealShares
    verdict: VerdictRules
    oil: OilRules

    @model_validator(mode="after")
    def _ranges_cover_fields(self) -> "Rules":
        missing = set(CLINICIAN_FIELDS) - set(self.clinician_ranges)
        if missing:
            raise ValueError(f"clinician_ranges is missing: {', '.join(sorted(missing))}")
        return self


def load_rules(path: Path) -> Rules:
    with path.open(encoding="utf-8") as fh:
        return Rules.model_validate(yaml.safe_load(fh))


@lru_cache
def get_rules() -> Rules:
    return load_rules(get_settings().config_dir / "rules.yaml")


# ---- Swaps and message text (config/swaps.yaml, config/messages.yaml) ----

LANGS = ("en", "ur", "ur_roman")
_PLACEHOLDER = re.compile(r"{(\w+)}")


class Text(BaseModel):
    """One piece of text in the three app languages."""

    en: str = Field(min_length=1)
    ur: str = Field(min_length=1)
    ur_roman: str = Field(min_length=1)

    @model_validator(mode="after")
    def _same_placeholders(self) -> "Text":
        names = {lang: set(_PLACEHOLDER.findall(getattr(self, lang))) for lang in LANGS}
        if not (names["en"] == names["ur"] == names["ur_roman"]):
            raise ValueError(f"placeholders differ between languages: {names}")
        return self

    def get(self, lang: str) -> str:
        return getattr(self, lang if lang in LANGS else "en")


class SwapTrigger(BaseModel):
    model_config = {"extra": "forbid"}

    category: str | None = None
    carbs_over_pct: Decimal | None = None
    kcal_over_pct: Decimal | None = None
    sugar_rule_failed: bool | None = None
    fat_level: Literal["low", "medium", "high"] | None = None
    meal_type: str | None = None
    food: str | None = None


class Swap(Text):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    trigger: SwapTrigger


class Swaps(BaseModel):
    swaps: list[Swap] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_and_default(self) -> "Swaps":
        ids = [s.id for s in self.swaps]
        if len(ids) != len(set(ids)):
            raise ValueError("swap ids must be unique")
        if self.swaps[-1].trigger.model_dump(exclude_none=True):
            raise ValueError("the last swap must have an empty trigger (the default)")
        return self


class Messages(BaseModel):
    verdict_labels: dict[Literal["green", "yellow", "red", "none"], Text]
    meal_names: dict[str, Text]
    reasons: dict[str, Text]
    notes: dict[str, Text]

    @model_validator(mode="after")
    def _complete(self) -> "Messages":
        need = {
            "verdict_labels": {"green", "yellow", "red", "none"},
            "meal_names": set(MEAL_TYPES),
            "reasons": set(REASON_CODES),
            "notes": set(NOTE_CODES),
        }
        for section, keys in need.items():
            missing = keys - set(getattr(self, section))
            if missing:
                raise ValueError(f"messages.{section} is missing: {', '.join(sorted(missing))}")
        return self


REASON_CODES = (
    "carbs_over_meal",
    "kcal_over_meal",
    "day_carbs_over",
    "day_kcal_over",
    "day_carbs_used_up",
    "sugar_over",
    "within_target",
)
NOTE_CODES = ("footer", "insulin", "estimate", "hypo_help", "not_eligible", "ramadan")


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_swaps(path: Path) -> Swaps:
    return Swaps.model_validate(_load_yaml(path))


def load_messages(path: Path) -> Messages:
    return Messages.model_validate(_load_yaml(path))


@lru_cache
def get_swaps() -> Swaps:
    return load_swaps(get_settings().config_dir / "swaps.yaml")


@lru_cache
def get_messages() -> Messages:
    return load_messages(get_settings().config_dir / "messages.yaml")
