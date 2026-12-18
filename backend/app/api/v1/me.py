import json

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.account.service import delete_account, export_data
from app.auth.deps import current_user
from app.db.session import get_db
from app.models.user import User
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
