import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

MealType = Literal["breakfast", "lunch", "dinner", "snack", "suhoor", "iftar", "night_snack"]
FatLevel = Literal["low", "medium", "high"]
VerdictCode = Literal["green", "yellow", "red", "none"]


class MealItemIn(BaseModel):
    """A food by its code, with either grams or a portion in a local unit (D3.12)."""

    food_code: str = Field(..., min_length=2, max_length=64, examples=["roti_wheat"])
    grams: Decimal | None = Field(None, gt=0, le=2000)
    portion_unit: str | None = Field(None, max_length=32, examples=["roti"])
    portion_count: Decimal | None = Field(None, gt=0, le=20, examples=[2])
    fat_level: FatLevel | None = Field(None, description="Oil level; curries and fried foods only")

    @model_validator(mode="after")
    def _amount(self) -> "MealItemIn":
        has_grams = self.grams is not None
        has_portion = self.portion_unit is not None
        if has_grams == has_portion:
            raise ValueError("give either grams or a portion_unit (with portion_count)")
        if has_portion and self.portion_count is None:
            self.portion_count = Decimal(1)
        if has_grams and self.portion_count is not None:
            raise ValueError("portion_count goes with portion_unit, not grams")
        return self


class ManualMealIn(BaseModel):
    meal_type: MealType
    items: list[MealItemIn] = Field(..., min_length=1, max_length=20)
    logged_on: date | None = Field(None, description="Day the meal counts for; default today")
    save: bool = Field(True, description="False: get the verdict without logging (D3.11)")
    client_ref: str | None = Field(
        None,
        max_length=64,
        pattern=r"^[A-Za-z0-9._-]+$",
        description="The app's own id for this meal: sending it again returns the meal already "
        "saved instead of a copy (D7.10)",
    )


class MealItemOut(BaseModel):
    food_code: str
    name: str
    category: str
    verified: bool = Field(description="False: estimated food values; show a tag")
    grams: float
    portion_unit: str | None
    portion_count: float | None
    fat_level: FatLevel | None
    kcal: int
    carbs_g: float
    sugar_g: float
    protein_g: float
    fat_g: float
    fiber_g: float
    is_mine: bool = Field(False, description="The user's own food and values (My foods)")


class NutrientTotals(BaseModel):
    kcal: int
    carbs_g: float
    sugar_g: float
    fiber_g: float
    protein_g: float
    fat_g: float
    sodium_mg: int


class ReasonCode(BaseModel):
    code: str
    params: dict[str, int]


class VerdictOut(BaseModel):
    code: VerdictCode
    label: str = Field(description="Short words that go with the colour (section 9)")
    reasons: list[str] = Field(description="Up to two, most serious first, in the user's language")
    reason_codes: list[ReasonCode]
    swap: str | None
    swap_id: str | None
    notes: list[str] = Field(description="Insulin note, estimate note, help card, footer")
    note_codes: list[str]
    is_estimate: bool
    kcal_range: tuple[int, int] | None = Field(description="Best estimate to high end")
    carbs_range: tuple[int, int] | None


class BudgetOut(BaseModel):
    meal_type: MealType
    kcal: int
    carbs_g: int
    sugar_limit_g: float = Field(description="For sugar from sweets and drinks")


class DayOut(BaseModel):
    """The day including this meal."""

    date: date
    kcal: int
    carbs_g: int
    kcal_target: int | None
    carbs_target: int | None
    kcal_left: int | None
    carbs_left: int | None


class MealOut(BaseModel):
    id: uuid.UUID | None = Field(description="Null when save was false")
    saved: bool
    meal_type: MealType
    logged_on: date
    items: list[MealItemOut]
    totals: NutrientTotals
    verdict: VerdictOut
    budget: BudgetOut | None
    day: DayOut
    has_estimated_foods: bool
    rules_version: str


class MealListOut(BaseModel):
    meals: list[MealOut]


class DaySummaryOut(BaseModel):
    date: date
    kcal: int
    carbs_g: int
    sugar_g: int
    meals_count: int
    green_count: int
    yellow_count: int
    red_count: int
    kcal_target: int | None
    carbs_target: int | None
    sugar_target: int | None
    kcal_left: int | None
    carbs_left: int | None


class DayDetailOut(DaySummaryOut):
    meals: list[MealOut]


class WeekOut(BaseModel):
    end_date: date
    days: list[DaySummaryOut]
