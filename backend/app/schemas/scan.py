import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.food import FoodOut
from app.schemas.meal import FatLevel, MealItemIn, MealType

ScanStatus = Literal["pending", "ready", "needs_manual_entry", "failed"]
FlagReason = Literal["low_confidence", "size_uncertain", "unusual_amount", "not_recognised"]


class ScanItemOut(BaseModel):
    """One food the model found, mapped to the food table. The model's own words are not sent."""

    id: uuid.UUID
    position: int
    food: FoodOut = Field(description="Food table entry, with portions for the stepper")
    grams: float
    portion_unit: str | None
    portion_count: float | None
    fat_level: FatLevel | None
    confidence: float
    flagged: bool = Field(description="Show a small 'check this' badge (section 9)")
    flag_reasons: list[FlagReason]
    is_unknown: bool = Field(description="Not recognised; a generic food of its group was used")


class ScanOut(BaseModel):
    id: uuid.UUID
    status: ScanStatus
    meal_type: MealType
    taken_at: datetime
    not_food: bool = Field(description="Open the confirm screen empty, with search")
    error_code: str | None = Field(description="invalid_model_output or model_unavailable")
    items: list[ScanItemOut]
    confirmed_meal_id: uuid.UUID | None


class ConfirmItemIn(MealItemIn):
    scan_item_id: uuid.UUID | None = Field(
        None, description="The draft item this came from; leave out for items the user added"
    )


class ConfirmIn(BaseModel):
    items: list[ConfirmItemIn] = Field(..., min_length=1, max_length=20)
    meal_type: MealType | None = Field(None, description="Default: the scan's meal type")
    save: bool = Field(True, description="False: get the verdict without logging")
