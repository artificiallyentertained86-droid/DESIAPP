"""Meal photo scans: upload, poll and confirm (spec sections 6 and 8)."""

import uuid
from dataclasses import replace
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.meals import service as meals
from app.models.food import Food
from app.models.meal import MealLog, Scan, ScanItem
from app.models.user import User
from app.schemas.food import food_out
from app.schemas.meal import MealOut
from app.schemas.scan import ConfirmIn, ScanItemOut, ScanOut
from app.vision.client import VisionClient
from app.vision.images import prepare_image
from app.vision.process import analyze_scan
from app.vision.runner import ScanRunner
from app.vision.store import ImageStore

CONFIRMABLE = {"ready", "needs_manual_entry", "failed"}
SAME_GRAMS = Decimal(1)  # an amount within 1 g of the draft counts as unchanged (D4.11)


def _start_of_today() -> datetime:
    tz = ZoneInfo(get_settings().app_timezone)
    return datetime.combine(meals.today(), time.min, tzinfo=tz)


def create_scan(
    session: Session,
    user: User,
    *,
    data: bytes,
    meal_type: str,
    taken_at: datetime | None = None,
    client: VisionClient,
    runner: ScanRunner,
    store: ImageStore,
) -> tuple[ScanOut, bool]:
    """Store the photo and analyse it. Returns (scan, finished within the wait)."""
    settings = get_settings()
    meals._profile_and_targets(session, user)  # profile_required before using the model

    scans_today = session.scalar(
        select(func.count())
        .select_from(Scan)
        .where(Scan.user_id == user.id, Scan.created_at >= _start_of_today())
    )
    if scans_today >= settings.scans_per_day:
        raise AppError(
            "scan_limit_reached",
            f"You can scan {settings.scans_per_day} meals a day. Add this meal by search.",
            429,
        )
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise AppError(
            "payload_too_large", f"Photos can be up to {settings.max_upload_mb} MB.", 413
        )

    now = clock.now()
    if taken_at is not None:
        if taken_at.tzinfo is None:
            raise AppError("validation_error", "taken_at needs a time zone", 422)
        if not (now - timedelta(days=7) <= taken_at <= now + timedelta(minutes=5)):
            raise AppError("validation_error", "taken_at must be within the last 7 days", 422)
    image = prepare_image(data)
    scan = Scan(
        id=uuid.uuid4(),
        user_id=user.id,
        taken_at=taken_at or now,
        created_at=now,
        meal_type=meal_type,
        status="pending",
    )
    scan.image_url = store.save(f"{user.id}/{scan.id}.jpg", image)
    session.add(scan)
    session.commit()

    scan_id = scan.id
    finished = runner.run(
        lambda job_session: analyze_scan(job_session, scan_id, image, client),
        settings.scan_sync_wait_seconds,
    )
    session.refresh(scan)
    return scan_out(session, scan, user), finished


def _own_scan(session: Session, user: User, scan_id: uuid.UUID) -> Scan:
    scan = session.scalar(
        select(Scan)
        .where(Scan.id == scan_id)
        .options(selectinload(Scan.items).selectinload(ScanItem.food).selectinload(Food.portions))
    )
    if scan is None or scan.user_id != user.id:
        raise AppError("not_found", "Scan not found", 404)
    return scan


def _confirmed_meal(session: Session, scan: Scan) -> uuid.UUID | None:
    return session.scalar(select(MealLog.id).where(MealLog.scan_id == scan.id))


def scan_out(session: Session, scan: Scan, user: User) -> ScanOut:
    scan = _own_scan(session, user, scan.id)
    return ScanOut(
        id=scan.id,
        status=scan.status,
        meal_type=scan.meal_type,
        taken_at=scan.taken_at,
        not_food=scan.not_food,
        error_code=scan.error_code,
        items=[
            ScanItemOut(
                id=i.id,
                position=i.position,
                food=food_out(i.food, user.language),
                grams=float(i.grams),
                portion_unit=i.portion_unit,
                portion_count=None if i.portion_count is None else float(i.portion_count),
                fat_level=i.fat_level,
                confidence=float(i.confidence or 0),
                flagged=i.flagged,
                flag_reasons=i.flag_reasons or [],
                is_unknown=i.is_unknown,
            )
            for i in scan.items
        ],
        confirmed_meal_id=_confirmed_meal(session, scan),
    )


def get_scan(session: Session, user: User, scan_id: uuid.UUID) -> ScanOut:
    return scan_out(session, _own_scan(session, user, scan_id), user)


def confirm_scan(session: Session, user: User, scan_id: uuid.UUID, body: ConfirmIn) -> MealOut:
    """Judge the user's checked items. Items they left unchanged keep the model's doubt."""
    scan = _own_scan(session, user, scan_id)
    if scan.status not in CONFIRMABLE:
        raise AppError("scan_not_ready", "The photo is still being analysed.", 409)
    if body.save and _confirmed_meal(session, scan) is not None:
        # A preview is still allowed: the 'wrong result' report recomputes what was shown.
        raise AppError("already_confirmed", "This scan is already in the diary.", 409)

    drafts = {i.id: i for i in scan.items}
    unknown_links = [
        i.scan_item_id for i in body.items if i.scan_item_id and i.scan_item_id not in drafts
    ]
    if unknown_links:
        raise AppError("validation_error", "scan_item_id does not belong to this scan", 422)

    resolved = meals.resolve_items(session, user, body.items)
    kept: set[uuid.UUID] = set()
    for item_in, r in zip(body.items, resolved, strict=True):
        draft = drafts.get(item_in.scan_item_id) if item_in.scan_item_id else None
        if draft is None:
            continue
        unchanged = draft.food_id == r.food.id and abs(draft.grams - r.item.grams) <= SAME_GRAMS
        if unchanged:
            kept.add(draft.id)
            if draft.flagged:
                r.item = replace(r.item, uncertain=True)

    if body.save:
        for draft in scan.items:  # saved with the meal log's commit
            draft.user_edited = draft.id not in kept
    return meals.log_items(
        session,
        user,
        meal_type=body.meal_type or scan.meal_type,
        day=scan.taken_at.astimezone(ZoneInfo(get_settings().app_timezone)).date(),
        resolved=resolved,
        save=body.save,
        scan_id=scan.id if body.save else None,
    )
