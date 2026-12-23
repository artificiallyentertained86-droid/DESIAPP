"""Export and delete a user's data (spec section 11, item 6; DECISIONS D7.1, D7.2)."""

import logging

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.audit import record
from app.core import clock
from app.meals.service import meal_out
from app.models.auth import OtpCode
from app.models.food import Food
from app.models.meal import MealLog, MealLogItem, Scan, ScanItem
from app.models.report import ResultReport
from app.models.user import User
from app.schemas.food import food_out
from app.targets.service import me
from app.vision.store import ImageStore

log = logging.getLogger(__name__)

EXPORT_FORMAT = "desiplate-export-1"


def export_data(session: Session, user: User) -> dict:
    """Everything stored about the user, as one JSON document. No photos, codes or tokens."""
    meals = session.scalars(
        select(MealLog)
        .where(MealLog.user_id == user.id)
        .options(selectinload(MealLog.items).selectinload(MealLogItem.food))
        .order_by(MealLog.logged_on, MealLog.created_at)
    )
    scans = session.scalars(
        select(Scan)
        .where(Scan.user_id == user.id)
        .options(selectinload(Scan.items).selectinload(ScanItem.food))
        .order_by(Scan.taken_at)
    )
    reports = session.scalars(
        select(ResultReport)
        .where(ResultReport.user_id == user.id)
        .order_by(ResultReport.created_at)
    )
    record(session, "data_exported", user.id)
    session.commit()
    return {
        "format": EXPORT_FORMAT,
        "exported_at": clock.now().isoformat(),
        "account": {
            "email": user.email,
            "language": user.language,
            "consent_at": user.consent_at.isoformat() if user.consent_at else None,
            "created_at": user.created_at.isoformat(),
        },
        "me": me(session, user).model_dump(mode="json"),
        "meals": [meal_out(m, user, saved=True).model_dump(mode="json") for m in meals],
        "scans": [
            {
                "id": str(s.id),
                "taken_at": s.taken_at.isoformat(),
                "meal_type": s.meal_type,
                "status": s.status,
                "not_food": s.not_food,
                "photo_kept": s.image_url is not None,
                "model": s.model_name,
                "items": [
                    {
                        "food_code": i.food.code if i.food else None,
                        "detected_name": i.detected_name,
                        "grams": float(i.grams),
                        "confidence": float(i.confidence) if i.confidence is not None else None,
                        "flagged": i.flagged,
                    }
                    for i in s.items
                ],
            }
            for s in scans
        ],
        "wrong_result_reports": [
            {
                "sent_at": r.created_at.isoformat(),
                "reason": r.reason,
                "comment": r.comment,
                "status": r.status,
                "review_note": r.review_note,
            }
            for r in reports
        ],
        "my_foods": [
            food_out(f, user.language).model_dump(mode="json")
            for f in session.scalars(
                select(Food)
                .where(Food.owner_id == user.id)
                .options(selectinload(Food.portions))
                .order_by(Food.created_at)
            )
        ],
    }


def delete_account(session: Session, user: User, store: ImageStore) -> None:
    """Delete the user, every row that belongs to them, and their photos."""
    urls = list(
        session.scalars(
            select(Scan.image_url).where(Scan.user_id == user.id, Scan.image_url.is_not(None))
        )
    )
    meals = session.scalar(select(func.count()).where(MealLog.user_id == user.id))
    scans = session.scalar(select(func.count()).where(Scan.user_id == user.id))
    if user.email:
        session.execute(delete(OtpCode).where(OtpCode.contact == user.email))
    # Meals and scans first: their items point at the user's own foods (D9.1), which are
    # deleted next. Profile, targets, summaries and tokens go with the user (ON DELETE CASCADE).
    session.execute(delete(MealLog).where(MealLog.user_id == user.id))
    session.execute(delete(Scan).where(Scan.user_id == user.id))
    session.execute(delete(Food).where(Food.owner_id == user.id))
    session.delete(user)
    record(session, "account_deleted", None, {"meals": meals, "scans": scans, "photos": len(urls)})
    session.commit()
    # Photos after the commit: a failed delete leaves an orphan file for the purge job, never a
    # half-deleted account.
    for url in urls:
        try:
            store.delete(url)
        except Exception:  # noqa: BLE001
            log.exception("could not delete a photo of a deleted account")
