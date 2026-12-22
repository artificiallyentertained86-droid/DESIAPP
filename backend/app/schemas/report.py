import uuid
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.meal import MealType
from app.schemas.scan import ConfirmItemIn

ReportReason = Literal["wrong_food", "wrong_amount", "wrong_verdict", "other"]


class ReportIn(BaseModel):
    """A 'wrong result' report (D8.11). The server recomputes everything it stores."""

    scan_id: uuid.UUID | None = Field(None, description="The scan, when the meal had a photo")
    meal_type: MealType
    items: list[ConfirmItemIn] = Field(
        ..., min_length=1, max_length=20, description="The items as they were on screen"
    )
    reason: ReportReason
    comment: str | None = Field(None, max_length=500)
    consent: Literal[True] = Field(
        description="The user agreed to share the photo and meal with the review team"
    )


class ReportOut(BaseModel):
    id: uuid.UUID
    status: str
