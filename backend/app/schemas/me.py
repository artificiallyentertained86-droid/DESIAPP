import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.user import User
from app.schemas.food import Language

Sex = Literal["male", "female"]
Activity = Literal["sedentary", "light", "moderate", "active"]
DiabetesType = Literal["type1", "type2", "prediabetes", "gestational", "other"]
Goal = Literal["lose", "maintain", "gain"]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str | None
    phone: str | None
    language: Language
    consent_at: datetime | None


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        phone=user.phone,
        language=user.language,
        consent_at=user.consent_at,
    )


class ProfileIn(BaseModel):
    birth_year: int = Field(..., ge=1900, le=2100, examples=[1980])
    sex: Sex
    height_cm: Decimal = Field(..., ge=50, le=250, decimal_places=1)
    weight_kg: Decimal = Field(..., ge=20, le=350, decimal_places=1)
    activity_level: Activity
    diabetes_type: DiabetesType
    goal: Goal
    uses_insulin: bool = False
    is_pregnant: bool = False
    language: Language | None = Field(None, description="Change the app language")

    @model_validator(mode="after")
    def _check(self) -> "ProfileIn":
        if self.sex == "male" and (self.is_pregnant or self.diabetes_type == "gestational"):
            raise ValueError("is_pregnant and gestational diabetes apply only to sex female")
        return self


class ProfileOut(BaseModel):
    birth_year: int
    age: int = Field(description="Current year minus birth year")
    sex: Sex
    height_cm: float
    weight_kg: float
    activity_level: Activity
    diabetes_type: DiabetesType
    goal: Goal
    uses_insulin: bool
    is_pregnant: bool


class EligibilityOut(BaseModel):
    eligible: bool
    reason: Literal["no_profile", "under_18", "pregnant"] | None = None
    message: str | None = None


class TargetsOut(BaseModel):
    kcal_day: int
    carbs_g_day: int
    sugar_g_day: int = Field(description="Upper limit for free sugar")
    fat_g_day: int
    fiber_g_day: int = Field(description="At least this much")
    sodium_mg_day: int = Field(description="Upper limit")
    carbs_g_meal_max: int | None
    source: Literal["calculated", "clinician"]
    clinician_fields: list[str] = Field(description="Fields set from the clinician's plan")
    floor_applied: bool = Field(description="Calories raised to the safe minimum")


class MealBudgetOut(BaseModel):
    meal_type: str
    share_pct: float
    kcal: int
    carbs_g: int


class WarningOut(BaseModel):
    code: str
    message: str


class SettingsOut(BaseModel):
    ramadan_mode: bool = Field(description="Meal slots are suhoor, iftar and night snack")
    is_ramadan: bool = Field(description="Ramadan today (Umm al-Qura calendar)")
    ramadan_prompt_due: bool = Field(
        description="Ramadan has started and the user has not been asked this year: offer it"
    )
    hijri_date: str = Field(description="Today in the Hijri calendar, YYYY-MM-DD")
    calorie_period: Literal["day", "week"] = Field(
        "day", description="The dashboard counts calories per day or per week, Monday to Sunday"
    )


class SettingsIn(BaseModel):
    language: Language | None = None
    ramadan_mode: bool | None = None
    dismiss_ramadan_prompt: bool = Field(False, description="The user said no to the offer")
    calorie_period: Literal["day", "week"] | None = None


class MeOut(BaseModel):
    user: UserOut
    settings: SettingsOut
    profile: ProfileOut | None
    eligibility: EligibilityOut
    targets: TargetsOut | None
    meal_budgets: list[MealBudgetOut]
    warnings: list[WarningOut]
    rules_version: str


class ClinicianTargetsIn(BaseModel):
    """Values from the user's clinician. Each one replaces its calculated value."""

    kcal_day: Decimal | None = None
    carbs_g_day: Decimal | None = None
    sugar_g_day: Decimal | None = None
    fat_g_day: Decimal | None = None
    fiber_g_day: Decimal | None = None
    sodium_mg_day: Decimal | None = None
    carbs_g_meal_max: Decimal | None = None
    clear: list[
        Literal[
            "kcal_day",
            "carbs_g_day",
            "sugar_g_day",
            "fat_g_day",
            "fiber_g_day",
            "sodium_mg_day",
            "carbs_g_meal_max",
        ]
    ] = Field(default_factory=list, description="Fields to return to the calculated value")
