"""Admin pages for the pilot: 'wrong result' reports, the pilot measures (D8.13, D8.14) and
foods users typed in and shared with the dietitian (D9.3)."""

import csv
import hashlib
import io
import statistics
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.admin.auth import csrf_ok
from app.admin.routes import _forbidden, _page, _session, _to_login, admin_enabled
from app.audit import record
from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models.food import Food
from app.models.meal import MealLog, Scan, ScanItem
from app.models.report import ResultReport
from app.models.user import User
from app.reports.service import release_photo
from app.vision.store import ImageStore, get_image_store

router = APIRouter(prefix="/admin", include_in_schema=False, dependencies=[Depends(admin_enabled)])

REASONS = {
    "wrong_food": "Wrong food",
    "wrong_amount": "Wrong amount",
    "wrong_verdict": "Verdict seems wrong",
    "other": "Other",
}
BENCHMARK_EMAIL = "benchmark@desiplate.local"


def user_code(user_id: uuid.UUID) -> str:
    """A short stable code instead of the email: reviewers do not need to know who (D8.13)."""
    return hashlib.sha256(f"desiplate-user:{user_id}".encode()).hexdigest()[:8]


# ------------------------------------------------------------------ reports


@router.get("/reports")
def report_list(request: Request, status: str = "open", db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    query = select(ResultReport).order_by(ResultReport.created_at.desc()).limit(500)
    if status in {"open", "reviewed"}:
        query = query.where(ResultReport.status == status)
    reports = list(db.scalars(query))
    open_count = len(list(db.scalars(select(ResultReport.id).where(ResultReport.status == "open"))))
    return _page(
        request,
        "reports.html",
        admin=session,
        reports=reports,
        shown=status,
        reasons=REASONS,
        open_count=open_count,
        user_code=user_code,
        notice=request.query_params.get("saved") and "Marked as reviewed.",
    )


def _report(db: Session, report_id: uuid.UUID) -> ResultReport:
    report = db.get(ResultReport, report_id)
    if report is None:
        raise AppError("not_found", "Report not found", 404)
    return report


@router.get("/reports/{report_id}")
def report_page(report_id: uuid.UUID, request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    report = _report(db, report_id)
    scan = db.get(Scan, report.scan_id) if report.scan_id else None
    return _page(
        request,
        "report.html",
        admin=session,
        report=report,
        snap=report.snapshot,
        reasons=REASONS,
        user_code=user_code(report.user_id),
        has_photo=bool(scan and scan.image_url),
    )


@router.get("/reports/{report_id}/photo")
def report_photo(
    report_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    store: ImageStore = Depends(get_image_store),
) -> Response:
    if not _session(request):
        return _to_login()
    report = _report(db, report_id)
    scan = db.get(Scan, report.scan_id) if report.scan_id else None
    if scan is None or not scan.image_url:
        raise AppError("not_found", "The photo is no longer stored", 404)
    return Response(store.load(scan.image_url), media_type="image/jpeg")


@router.post("/reports/{report_id}")
def review_report(
    report_id: uuid.UUID,
    request: Request,
    csrf: str = Form(""),
    note: str = Form("", max_length=2000),
    db: Session = Depends(get_db),
) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    if not csrf_ok(session, csrf):
        return _forbidden(request)
    report = _report(db, report_id)
    report.status = "reviewed"
    report.review_note = note.strip() or None
    report.reviewed_by = session.name
    report.reviewed_at = clock.now()
    release_photo(db, report)  # back to normal 30-day deletion (D8.12)
    record(db, "report_reviewed", None, {"admin": session.name, "report": str(report.id)})
    db.commit()
    return RedirectResponse("/admin/reports?saved=1", status_code=303)


# ------------------------------------------------------------------ pilot measures


def _week(moment: datetime, tz: ZoneInfo) -> date:
    day = moment.astimezone(tz).date()
    return day - timedelta(days=day.weekday())  # Monday


def pilot_measures(db: Session, weeks: int = 12) -> dict:
    """Section 12's pilot tracking from data already stored (D8.14)."""
    tz = ZoneInfo(get_settings().app_timezone)
    benchmark = db.scalar(select(User.id).where(User.email == BENCHMARK_EMAIL))
    since = clock.now() - timedelta(weeks=weeks)

    scans = db.execute(
        select(Scan.id, Scan.user_id, Scan.created_at).where(Scan.user_id != benchmark)
    ).all()
    first_scan: dict[uuid.UUID, datetime] = {}
    for _, user_id, at in scans:
        first_scan[user_id] = min(at, first_scan.get(user_id, at))

    edits = db.execute(
        select(ScanItem.user_edited, Scan.created_at)
        .join(Scan, ScanItem.scan_id == Scan.id)
        .join(MealLog, MealLog.scan_id == Scan.id)  # confirmed scans only
        .where(Scan.user_id != benchmark, Scan.created_at >= since)
    ).all()
    to_saved = db.execute(
        select(Scan.created_at, MealLog.created_at)
        .join(MealLog, MealLog.scan_id == Scan.id)
        .where(Scan.user_id != benchmark, Scan.created_at >= since)
    ).all()

    rows: dict[date, dict] = defaultdict(
        lambda: {"users": set(), "scans": 0, "items": 0, "edited": 0, "minutes": [], "new": 0}
    )
    for _, user_id, at in scans:
        if at < since:
            continue
        row = rows[_week(at, tz)]
        row["users"].add(user_id)
        row["scans"] += 1
    for at in first_scan.values():
        if at >= since:
            rows[_week(at, tz)]["new"] += 1
    for edited, at in edits:
        row = rows[_week(at, tz)]
        row["items"] += 1
        row["edited"] += bool(edited)
    for scanned, saved in to_saved:
        rows[_week(scanned, tz)]["minutes"].append((saved - scanned).total_seconds() / 60)

    table = [
        {
            "week": week,
            "active_users": len(r["users"]),
            "new_users": r["new"],
            "scans": r["scans"],
            "edited_share": r["edited"] / r["items"] if r["items"] else None,
            "median_minutes_to_saved": statistics.median(r["minutes"]) if r["minutes"] else None,
        }
        for week, r in sorted(rows.items(), reverse=True)
    ]

    # Week-four use: of people whose first scan was 28+ days ago, who scanned in days 21-28.
    now = clock.now()
    eligible = {u: at for u, at in first_scan.items() if now - at >= timedelta(days=28)}
    in_week_four = {
        user_id
        for _, user_id, at in scans
        if user_id in eligible and timedelta(days=21) <= at - eligible[user_id] < timedelta(days=28)
    }
    open_reports = len(
        list(db.scalars(select(ResultReport.id).where(ResultReport.status == "open")))
    )
    all_reports = len(list(db.scalars(select(ResultReport.id))))
    return {
        "weeks": table,
        "people": len(first_scan),
        "week_four": {"eligible": len(eligible), "scanning": len(in_week_four)},
        "reports": {"open": open_reports, "all": all_reports},
    }


@router.get("/pilot")
def pilot_page(request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    return _page(request, "pilot.html", admin=session, m=pilot_measures(db))


@router.get("/pilot.csv")
def pilot_csv(request: Request, db: Session = Depends(get_db)) -> Response:
    if not _session(request):
        return _to_login()
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["week_starting", "active_users", "new_users", "scans", "items_edited_share",
                "median_minutes_upload_to_saved"])  # fmt: skip
    for r in pilot_measures(db, weeks=52)["weeks"]:
        w.writerow([
            r["week"], r["active_users"], r["new_users"], r["scans"],
            "" if r["edited_share"] is None else f"{r['edited_share']:.2f}",
            "" if r["median_minutes_to_saved"] is None else f"{r['median_minutes_to_saved']:.1f}",
        ])  # fmt: skip
    return Response(
        out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pilot_weeks.csv"'},
    )


# ------------------------------------------------------------------ foods users shared (D9.3)


def _per_serving(food: Food) -> dict:
    portion = next((p for p in food.portions if p.is_default), None) or food.portions[0]
    grams = portion.grams

    def part(value):
        return float((value * grams / 100).quantize(Decimal("0.1")))

    return {
        "serving": f"1 {portion.label_en} ({grams.normalize():f} g)",
        "kcal": round(float(food.kcal_100g * grams / 100)),
        "carbs": part(food.carbs_100g),
        "protein": part(food.protein_100g),
        "fat": part(food.fat_100g),
        "sugar": part(food.sugar_100g),
        "fiber": part(food.fiber_100g),
    }


@router.get("/user-foods")
def user_food_list(
    request: Request, status: str = "open", db: Session = Depends(get_db)
) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    query = (
        select(Food)
        .where(Food.owner_id.is_not(None), Food.shared_with_dietitian.is_(True))
        .options(selectinload(Food.portions))
        .order_by(Food.created_at.desc())
        .limit(500)
    )
    if status == "open":
        query = query.where(Food.shared_reviewed_at.is_(None))
    elif status == "reviewed":
        query = query.where(Food.shared_reviewed_at.is_not(None))
    foods = list(db.scalars(query))
    open_count = db.scalar(
        select(func.count()).where(
            Food.owner_id.is_not(None),
            Food.shared_with_dietitian.is_(True),
            Food.shared_reviewed_at.is_(None),
        )
    )
    return _page(
        request,
        "user_foods.html",
        admin=session,
        foods=[(f, _per_serving(f)) for f in foods],
        shown=status,
        open_count=open_count,
        user_code=user_code,
        notice=request.query_params.get("saved") and "Marked as reviewed.",
    )


@router.post("/user-foods/{code}")
def review_user_food(
    code: str,
    request: Request,
    csrf: str = Form(""),
    note: str = Form("", max_length=2000),
    db: Session = Depends(get_db),
) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    if not csrf_ok(session, csrf):
        return _forbidden(request)
    food = db.scalar(
        select(Food).where(
            Food.code == code, Food.owner_id.is_not(None), Food.shared_with_dietitian.is_(True)
        )
    )
    if food is None:
        raise AppError("not_found", "Food not found", 404)
    food.shared_reviewed_at = clock.now()
    food.shared_review_note = note.strip() or None
    record(db, "user_food_reviewed", None, {"admin": session.name, "food": food.code})
    db.commit()
    return RedirectResponse("/admin/user-foods?saved=1", status_code=303)
