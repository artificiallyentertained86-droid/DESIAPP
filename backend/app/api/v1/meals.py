import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db.session import get_db
from app.meals import service
from app.models.user import User
from app.schemas.meal import DayDetailOut, ManualMealIn, MealListOut, MealOut, WeekOut

router = APIRouter(tags=["meals"])


@router.post("/meals/manual", response_model=MealOut)
def log_manual_meal(
    body: ManualMealIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> MealOut:
    """Log a meal without a photo and get its verdict.

    With `"save": false` the verdict comes back without logging the meal (the result screen
    shows it before "Save to diary"). Under-18 and pregnant users get verdict `none`.
    """
    return service.log_meal(db, user, body)


@router.get("/meals", response_model=MealListOut)
def list_meals(
    from_: date | None = Query(None, alias="from", description="Default: 6 days before `to`"),
    to: date | None = Query(None, description="Default: today"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> MealListOut:
    """Meal history, newest first, worded in the user's current language."""
    return MealListOut(meals=service.list_meals(db, user, from_, to))


@router.delete("/meals/{meal_id}", status_code=204, response_class=Response)
def delete_meal(
    meal_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    """Remove a meal from the diary; that day's summary is recounted."""
    service.delete_meal(db, user, meal_id)
    return Response(status_code=204)


@router.get("/summary/day", response_model=DayDetailOut)
def summary_day(
    date_: date | None = Query(None, alias="date", description="Default: today"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DayDetailOut:
    """A day's totals against targets, with its meals."""
    return service.day_summary(db, user, date_)


@router.get("/summary/week", response_model=WeekOut)
def summary_week(
    end_date: date | None = Query(None, description="Last day of the 7; default today"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> WeekOut:
    """Seven daily summaries with green, yellow and red counts, oldest first."""
    return service.week_summary(db, user, end_date)
