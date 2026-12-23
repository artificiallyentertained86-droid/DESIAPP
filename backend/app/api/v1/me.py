import json

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.account.service import delete_account, export_data
from app.auth.deps import current_user
from app.db.session import get_db
from app.foods import mine
from app.models.user import User
from app.schemas.food import FoodOut, Language, MyFoodIn, MyFoodListOut, food_out
from app.schemas.me import ClinicianTargetsIn, MeOut, ProfileIn, SettingsIn
from app.targets import service
from app.vision.store import ImageStore, get_image_store

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
def read_me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> MeOut:
    """Profile, eligibility, daily targets and meal budgets for the signed-in user."""
    return service.me(db, user)


@router.put("/profile", response_model=MeOut)
def put_profile(
    body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> MeOut:
    """Save the profile. Targets are recalculated; values from a clinician are kept.

    Under-18 and pregnant users get `eligibility.eligible = false` and no targets.
    """
    service.save_profile(db, user, body)
    return service.me(db, user)


@router.put("/targets", response_model=MeOut)
def put_targets(
    body: ClinicianTargetsIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> MeOut:
    """Enter targets from the user's clinician. Each value replaces only its own field."""
    service.save_clinician_targets(db, user, body)
    return service.me(db, user)


@router.put("/settings", response_model=MeOut)
def put_settings(
    body: SettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> MeOut:
    """Language and Ramadan mode. Answering the Ramadan offer (yes or no) stops it for the year."""
    service.save_settings(db, user, body)
    return service.me(db, user)


@router.get("/export")
def export_me(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    """Download everything stored about you as one JSON file (no photos, codes or tokens)."""
    body = json.dumps(export_data(db, user), ensure_ascii=False, indent=2)
    return Response(
        body,
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="desiplate-my-data.json"'},
    )


@router.delete("", status_code=204, response_class=Response)
def delete_me(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_image_store),
) -> Response:
    """Delete the account: profile, targets, meals, scans, photos and sessions. Cannot be undone."""
    delete_account(db, user, store)
    return Response(status_code=204)


# ---------------------------------------------------------------- My foods (D9.1)


@router.get("/foods", response_model=MyFoodListOut)
def my_foods(
    lang: Language = Query("en"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> MyFoodListOut:
    """Foods you typed in yourself, A to Z."""
    return MyFoodListOut(foods=[food_out(f, lang) for f in mine.list_my_foods(db, user)])


@router.post("/foods", response_model=FoodOut, status_code=201)
def add_my_food(
    body: MyFoodIn,
    lang: Language = Query("en"),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> FoodOut:
    """Save a food with your own values for one serving. Only you can see or log it."""
    return food_out(mine.create_my_food(db, user, body), lang)


@router.delete("/foods/{code}", status_code=204)
def remove_my_food(
    code: str, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    """Take one of your foods off your list. Meals already logged keep it."""
    mine.remove_my_food(db, user, code)
    return Response(status_code=204)
