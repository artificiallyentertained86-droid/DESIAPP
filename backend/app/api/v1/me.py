from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.me import ClinicianTargetsIn, MeOut, ProfileIn, SettingsIn
from app.targets import service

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
