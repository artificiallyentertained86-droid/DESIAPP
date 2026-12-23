from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.food import Food, FoodPortion

Language = Literal["en", "ur", "ur_roman"]
FoodCategory = Literal[
    "breads",
    "rice_dishes",
    "daal_legumes",
    "meat_curries",
    "vegetables",
    "snacks",
    "sweets",
    "drinks",
    "breakfast",
    "fruit",
    "extras",
]


class Nutrients(BaseModel):
    """Per 100 g as eaten. carbs_g is available carbohydrate, excluding fibre."""

    kcal: float
    carbs_g: float
    sugar_g: float
    fiber_g: float
    protein_g: float
    fat_g: float
    sodium_mg: float


class PortionOut(BaseModel):
    unit: str = Field(description="Unit code, for example roti, katori, plate_medium")
    label: str = Field(description="Unit label in the requested language")
    grams: float
    is_default: bool


class FoodOut(BaseModel):
    code: str
    name: str = Field(description="Name in the requested language")
    name_en: str
    name_ur: str
    name_roman: str
    category: str
    verified: bool = Field(description="False means estimated values; the app shows a tag")
    is_fallback: bool
    fat_adjustable: bool = Field(description="User can set oil level low, medium or high")
    gi: int | None
    per_100g: Nutrients
    portions: list[PortionOut]
    is_mine: bool = Field(
        False, description="A food this user typed in with their own values (My foods, D9.1)"
    )


class CachedFoodOut(FoodOut):
    search_names: list[str] = Field(
        description="Every name and alias, normalised like the server's search (offline search)"
    )


class FoodListOut(BaseModel):
    version: str = Field(description="Changes whenever the food table changes (also the ETag)")
    lang: Language
    foods: list[CachedFoodOut]


class MyFoodIn(BaseModel):
    """A food the user types in, with values for the serving they describe (D9.1, D9.2)."""

    name: str = Field(..., min_length=1, max_length=80, examples=["Chicken shami kabab"])
    category: FoodCategory = Field(
        description="Food group; sweets and drinks count towards the sugar rule"
    )
    serving_name: str = Field(..., min_length=1, max_length=32, examples=["piece"])
    serving_count: Decimal = Field(Decimal(1), gt=0, le=20, description="How many servings")
    grams: Decimal = Field(..., gt=0, le=2000, description="Weight of those servings together")
    kcal: Decimal = Field(..., ge=0, le=5000)
    carbs_g: Decimal = Field(..., ge=0, le=1000)
    protein_g: Decimal = Field(..., ge=0, le=1000)
    fat_g: Decimal = Field(..., ge=0, le=1000)
    sugar_g: Decimal = Field(Decimal(0), ge=0, le=1000)
    fiber_g: Decimal = Field(Decimal(0), ge=0, le=500)
    share_with_dietitian: bool = Field(
        False, description="Send it to the dietitian to consider for the food list"
    )

    @model_validator(mode="after")
    def _check(self) -> "MyFoodIn":
        self.name = " ".join(self.name.split())
        self.serving_name = " ".join(self.serving_name.split())
        if not self.name or not self.serving_name:
            raise ValueError("name and serving_name need some text")
        if self.sugar_g > self.carbs_g:
            raise ValueError("sugar is part of carbs, so it cannot be more than carbs")
        return self


class MyFoodListOut(BaseModel):
    foods: list[FoodOut]


class FoodSearchOut(BaseModel):
    query: str
    lang: Language
    results: list[FoodOut]


def _name(food: Food, lang: Language) -> str:
    return {"en": food.name_en, "ur": food.name_ur, "ur_roman": food.name_roman}[lang]


def _label(portion: FoodPortion, lang: Language) -> str:
    return {"en": portion.label_en, "ur": portion.label_ur, "ur_roman": portion.label_roman}[lang]


def food_out(food: Food, lang: Language) -> FoodOut:
    return FoodOut(
        code=food.code,
        name=_name(food, lang),
        name_en=food.name_en,
        name_ur=food.name_ur,
        name_roman=food.name_roman,
        category=food.category,
        verified=food.verified,
        is_fallback=food.is_fallback,
        fat_adjustable=food.fat_adjustable,
        gi=food.gi,
        per_100g=Nutrients(
            kcal=float(food.kcal_100g),
            carbs_g=float(food.carbs_100g),
            sugar_g=float(food.sugar_100g),
            fiber_g=float(food.fiber_100g),
            protein_g=float(food.protein_100g),
            fat_g=float(food.fat_100g),
            sodium_mg=float(food.sodium_mg_100g),
        ),
        portions=[
            PortionOut(
                unit=p.unit, label=_label(p, lang), grams=float(p.grams), is_default=p.is_default
            )
            for p in food.portions
        ],
        is_mine=food.owner_id is not None,
    )
