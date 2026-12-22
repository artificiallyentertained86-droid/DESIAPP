"""'Wrong result' reports (spec section 12 pilot; DECISIONS D8.11, D8.12)."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import record
from app.core import clock
from app.core.errors import AppError
from app.meals.service import log_meal
from app.models.meal import Scan
from app.models.report import ResultReport
from app.models.user import User
from app.scans.service import _own_scan, confirm_scan
from app.schemas.meal import ManualMealIn, MealItemIn, MealOut
from app.schemas.report import ReportIn
from app.schemas.scan import ConfirmIn

REPORTS_PER_DAY = 10
PHOTO_HOLD = timedelta(days=90)


def _snapshot(meal: MealOut, scan: Scan | None) -> dict:
    snapshot = {
        "meal_type": meal.meal_type,
        "items": [
            i.model_dump(mode="json", include={"food_code", "name", "grams", "fat_level"})
            for i in meal.items
        ],
        "totals": meal.totals.model_dump(mode="json"),
        "verdict": {
            k: v
            for k, v in meal.verdict.model_dump(mode="json").items()
            if k in {"code", "reason_codes", "swap_id", "note_codes", "is_estimate"}
        },
        "rules_version": meal.rules_version,
        "photo": False,
    }
    if scan is not None:
        snapshot |= {
            "photo": scan.image_url is not None,
            "model": scan.model_name,
            "model_draft": [
                {
                    "food_code": i.food.code,
                    "grams": float(i.grams),
                    "flagged": i.flagged,
                    "confidence": None if i.confidence is None else float(i.confidence),
                }
                for i in scan.items
            ],
        }
    return snapshot


def create_report(session: Session, user: User, body: ReportIn) -> ResultReport:
    now = clock.now()
    today = session.scalar(
        select(func.count()).where(
            ResultReport.user_id == user.id,
            ResultReport.created_at >= now - timedelta(days=1),
        )
    )
    if today >= REPORTS_PER_DAY:
        raise AppError("rate_limited", "Thank you: you have sent many reports today.", 429)

    scan = None
    if body.scan_id is not None:
        scan = _own_scan(session, user, body.scan_id)  # someone else's scan: 404
        meal = confirm_scan(
            session,
            user,
            scan.id,
            ConfirmIn(items=body.items, meal_type=body.meal_type, save=False),
        )
        if scan.image_url:
            scan.keep_until = now + PHOTO_HOLD  # kept for the reviewers (D8.12)
    else:
        items = [MealItemIn(**i.model_dump(exclude={"scan_item_id"})) for i in body.items]
        meal = log_meal(
            session, user, ManualMealIn(meal_type=body.meal_type, items=items, save=False)
        )

    report = ResultReport(
        user_id=user.id,
        scan_id=scan.id if scan else None,
        reason=body.reason,
        comment=(body.comment or "").strip() or None,
        snapshot=_snapshot(meal, scan),
        status="open",
    )
    session.add(report)
    record(session, "result_reported", user.id, {"reason": body.reason})
    session.commit()
    return report


def release_photo(session: Session, report: ResultReport) -> None:
    """After review the photo goes back to normal 30-day deletion."""
    if report.scan_id is not None:
        scan = session.get(Scan, report.scan_id)
        if scan is not None:
            scan.keep_until = None
