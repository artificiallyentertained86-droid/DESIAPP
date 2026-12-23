"""Logging meals, the diary and daily summaries. The verdict comes from app.rules.engine."""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.foods.mine import visible_to
from app.models.food import Food
from app.models.meal import DailySummary, MealLog, MealLogItem
from app.models.user import Profile, Target, User
from app.rules.config import get_messages, get_rules, get_swaps
from app.rules.engine import (
    DaySoFar,
    FoodValues,
    Judgement,
    MealItem,
    MealTotals,
    judge,
    meal_totals,
    render_notes,
    render_reasons,
    render_swap,
)
from app.schemas.meal import (
    BudgetOut,
    DayDetailOut,
    DayOut,
    DaySummaryOut,
    ManualMealIn,
    MealItemIn,
    MealItemOut,
    MealOut,
    NutrientTotals,
    ReasonCode,
    VerdictOut,
    WeekOut,
)
from app.targets.calculator import meal_budget, whole
from app.targets.service import compute, eligibility_of

MAX_DIARY_DAYS = 93


def today() -> date:
    return clock.now().astimezone(ZoneInfo(get_settings().app_timezone)).date()


def check_day(day: date) -> date:
    if day > today() + timedelta(days=1) or day < date(2020, 1, 1):
        raise AppError("validation_error", "logged_on must be a recent date", 422)
    return day


def _one(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.1")))


# ---------------------------------------------------------------- items


def food_values(food: Food) -> FoodValues:
    return FoodValues(
        code=food.code,
        category=food.category,
        kcal=food.kcal_100g,
        carbs=food.carbs_100g,
        sugar=food.sugar_100g,
        fiber=food.fiber_100g,
        protein=food.protein_100g,
        fat=food.fat_100g,
        sodium=food.sodium_mg_100g,
        fat_adjustable=food.fat_adjustable,
        verified=food.verified,
    )


@dataclass
class Resolved:
    """A requested item matched to its food, with its amount in grams."""

    food: Food
    item: MealItem
    portion_unit: str | None
    portion_count: Decimal | None


def resolve_items(session: Session, user: User, items: list[MealItemIn]) -> list[Resolved]:
    """Look up each food by code (shared foods and this user's own) and turn its portion into
    grams. Another user's food answers like an unknown code."""
    codes = {i.food_code for i in items}
    foods = {
        f.code: f
        for f in session.scalars(
            select(Food)
            .where(Food.code.in_(codes), Food.active.is_(True), visible_to(user))
            .options(selectinload(Food.portions))
        )
    }
    missing = sorted(codes - set(foods))
    if missing:
        raise AppError("unknown_food", f"Unknown food code: {', '.join(missing)}", 422)

    resolved = []
    for item in items:
        food = foods[item.food_code]
        if item.grams is not None:
            grams = item.grams
        else:
            portion = next((p for p in food.portions if p.unit == item.portion_unit), None)
            if portion is None:
                units = ", ".join(p.unit for p in food.portions)
                raise AppError(
                    "unit_not_available",
                    f"{food.code} is measured in: {units} (or grams)",
                    422,
                )
            grams = portion.grams * item.portion_count
        if grams > 2000:
            raise AppError("validation_error", f"{food.code}: more than 2000 g", 422)
        resolved.append(
            Resolved(
                food=food,
                item=MealItem(food=food_values(food), grams=grams, fat_level=item.fat_level),
                portion_unit=item.portion_unit,
                portion_count=item.portion_count,
            )
        )
    return resolved


# ---------------------------------------------------------------- day context


def day_so_far(
    session: Session, user: User, day: date, exclude: uuid.UUID | None = None
) -> DaySoFar:
    stmt = select(
        func.coalesce(func.sum(MealLog.kcal), 0), func.coalesce(func.sum(MealLog.carbs_g), 0)
    ).where(MealLog.user_id == user.id, MealLog.logged_on == day)
    if exclude is not None:
        stmt = stmt.where(MealLog.id != exclude)
    kcal, carbs = session.execute(stmt).one()
    return DaySoFar(kcal=Decimal(kcal), carbs_g=Decimal(carbs))


def _profile_and_targets(session: Session, user: User):
    profile = session.scalar(select(Profile).where(Profile.user_id == user.id))
    if profile is None:
        raise AppError("profile_required", "Set up your profile first.", 409)
    rules = get_rules()
    if not eligibility_of(profile, rules).eligible:
        return profile, None
    row = session.scalar(select(Target).where(Target.user_id == user.id))
    return profile, compute(profile, row, rules).targets


# ---------------------------------------------------------------- logging


def _by_client_ref(session: Session, user: User, client_ref: str) -> MealLog | None:
    return session.scalar(
        select(MealLog)
        .where(MealLog.user_id == user.id, MealLog.client_ref == client_ref)
        .options(selectinload(MealLog.items).selectinload(MealLogItem.food))
    )


def log_meal(session: Session, user: User, body: ManualMealIn) -> MealOut:
    day = check_day(body.logged_on or today())
    _profile_and_targets(session, user)  # profile_required before anything else
    if body.save and body.client_ref:
        # Sent again from the app's offline queue (an answer was lost): no second copy.
        existing = _by_client_ref(session, user, body.client_ref)
        if existing is not None:
            return meal_out(existing, user, saved=True)
    resolved = resolve_items(session, user, body.items)
    try:
        return log_items(
            session,
            user,
            meal_type=body.meal_type,
            day=day,
            resolved=resolved,
            save=body.save,
            client_ref=body.client_ref if body.save else None,
        )
    except IntegrityError:
        # The same meal arrived twice at the same moment; the other request saved it.
        session.rollback()
        existing = _by_client_ref(session, user, body.client_ref or "")
        if existing is None:
            raise
        return meal_out(existing, user, saved=True)


def log_items(
    session: Session,
    user: User,
    *,
    meal_type: str,
    day: date,
    resolved: list[Resolved],
    save: bool,
    scan_id: uuid.UUID | None = None,
    client_ref: str | None = None,
) -> MealOut:
    """Judge a meal and, when `save` is true, log it and recount the day."""
    rules, swaps = get_rules(), get_swaps()
    profile, targets = _profile_and_targets(session, user)
    totals = meal_totals([r.item for r in resolved], rules)
    before = day_so_far(session, user, day)

    judgement = None
    budget = None
    if targets is not None:
        budget = meal_budget(targets, meal_type, rules)
        judgement = judge(
            totals, budget, targets, before, rules, swaps, uses_insulin=profile.uses_insulin
        )

    log = MealLog(
        id=uuid.uuid4(),
        user_id=user.id,
        scan_id=scan_id,
        meal_type=meal_type,
        logged_on=day,
        rules_version=rules.version,
        client_ref=client_ref,
        **_stored_judgement(totals, judgement),
    )
    log.items = [
        MealLogItem(
            food_id=r.food.id,
            food=r.food,
            position=n,
            grams=r.item.grams,
            portion_unit=r.portion_unit,
            portion_count=r.portion_count,
            fat_level=part.fat_level,
            uncertain=r.item.uncertain,
            kcal=part.kcal,
            carbs_g=part.carbs_g,
            sugar_g=part.sugar_g,
            fiber_g=part.fiber_g,
            protein_g=part.protein_g,
            fat_g=part.fat_g,
            sodium_mg=part.sodium_mg,
        )
        for n, (r, part) in enumerate(zip(resolved, totals.items, strict=True))
    ]

    if save:
        session.add(log)
        session.flush()
        rebuild_summary(session, user, day)
        session.commit()

    return meal_out(log, user, saved=save, before=before, targets=targets, budget=budget)


def _stored_judgement(totals: MealTotals, j: Judgement | None) -> dict:
    values = dict(
        kcal=totals.kcal,
        carbs_g=totals.carbs_g,
        sugar_g=totals.sugar_g,
        fat_g=totals.fat_g,
        fiber_g=totals.fiber_g,
        protein_g=totals.protein_g,
        sodium_mg=totals.sodium_mg,
        is_estimate=totals.is_estimate,
    )
    if j is None:
        return values | dict(
            verdict="none", reasons_json=[], notes_json=["not_eligible", "footer"], swap_id=None
        )
    return values | dict(
        verdict=j.verdict,
        reasons_json=[{"code": r.code, "level": r.level, "params": r.params} for r in j.reasons],
        notes_json=list(j.notes),
        swap_id=j.swap_id,
        judged_kcal=j.judged_kcal,
        judged_carbs_g=j.judged_carbs_g,
    )


# ---------------------------------------------------------------- reading


def meal_out(
    log: MealLog,
    user: User,
    *,
    saved: bool,
    before: DaySoFar | None = None,
    targets=None,
    budget=None,
) -> MealOut:
    rules, messages, swaps = get_rules(), get_messages(), get_swaps()
    lang = user.language
    reasons = log.reasons_json or []
    notes = log.notes_json or []
    estimate = log.is_estimate and log.judged_kcal is not None

    if before is not None:
        day_kcal, day_carbs = before.kcal + log.kcal, before.carbs_g + log.carbs_g
    else:
        day_kcal, day_carbs = log.kcal, log.carbs_g

    def left(target, used):
        return None if target is None else int(whole(target - used))

    return MealOut(
        id=log.id if saved else None,
        saved=saved,
        meal_type=log.meal_type,
        logged_on=log.logged_on,
        items=[
            MealItemOut(
                food_code=i.food.code,
                name={"en": i.food.name_en, "ur": i.food.name_ur, "ur_roman": i.food.name_roman}[
                    lang
                ],
                category=i.food.category,
                verified=i.food.verified,
                grams=_one(i.grams),
                portion_unit=i.portion_unit,
                portion_count=None if i.portion_count is None else float(i.portion_count),
                fat_level=i.fat_level,
                kcal=int(whole(i.kcal)),
                carbs_g=_one(i.carbs_g),
                sugar_g=_one(i.sugar_g),
                protein_g=_one(i.protein_g),
                fat_g=_one(i.fat_g),
                fiber_g=_one(i.fiber_g),
                is_mine=i.food.owner_id is not None,
            )
            for i in log.items
        ],
        totals=NutrientTotals(
            kcal=int(whole(log.kcal)),
            carbs_g=_one(log.carbs_g),
            sugar_g=_one(log.sugar_g),
            fiber_g=_one(log.fiber_g),
            protein_g=_one(log.protein_g),
            fat_g=_one(log.fat_g),
            sodium_mg=int(whole(log.sodium_mg)),
        ),
        verdict=VerdictOut(
            code=log.verdict,
            label=messages.verdict_labels[log.verdict].get(lang),
            reasons=render_reasons(reasons, log.meal_type, lang, messages),
            reason_codes=[ReasonCode(code=r["code"], params=r["params"]) for r in reasons],
            swap=render_swap(log.swap_id, lang, swaps),
            swap_id=log.swap_id,
            notes=render_notes(notes, lang, messages),
            note_codes=notes,
            is_estimate=log.is_estimate,
            kcal_range=(int(whole(log.kcal)), int(whole(log.judged_kcal))) if estimate else None,
            carbs_range=(
                (int(whole(log.carbs_g)), int(whole(log.judged_carbs_g))) if estimate else None
            ),
        ),
        budget=None
        if budget is None
        else BudgetOut(
            meal_type=log.meal_type,
            kcal=int(budget.kcal),
            carbs_g=int(budget.carbs_g),
            sugar_limit_g=float(
                (budget.kcal * rules.verdict.sugar_pct_of_meal_kcal / 100 / 4).quantize(
                    Decimal("0.1")
                )
            ),
        ),
        day=DayOut(
            date=log.logged_on,
            kcal=int(whole(day_kcal)),
            carbs_g=int(whole(day_carbs)),
            kcal_target=None if targets is None else int(targets.kcal_day),
            carbs_target=None if targets is None else int(targets.carbs_g_day),
            kcal_left=left(None if targets is None else targets.kcal_day, day_kcal),
            carbs_left=left(None if targets is None else targets.carbs_g_day, day_carbs),
        ),
        # A user's own food is their values, not an estimate of ours (D9.1).
        has_estimated_foods=any(not i.food.verified and i.food.owner_id is None for i in log.items),
        rules_version=log.rules_version,
    )


def _logs(session: Session, user: User, start: date, end: date) -> list[MealLog]:
    return list(
        session.scalars(
            select(MealLog)
            .where(MealLog.user_id == user.id, MealLog.logged_on.between(start, end))
            .options(selectinload(MealLog.items).selectinload(MealLogItem.food))
            .order_by(MealLog.logged_on.desc(), MealLog.created_at.desc())
        )
    )


def list_meals(session: Session, user: User, start: date | None, end: date | None) -> list[MealOut]:
    end = end or today()
    start = start or end - timedelta(days=6)
    if start > end or (end - start).days >= MAX_DIARY_DAYS:
        raise AppError(
            "validation_error", f"from must be before to, within {MAX_DIARY_DAYS} days", 422
        )
    return [meal_out(log, user, saved=True) for log in _logs(session, user, start, end)]


def delete_meal(session: Session, user: User, meal_id: uuid.UUID) -> None:
    log = session.get(MealLog, meal_id)
    if log is None or log.user_id != user.id:  # another user's meal looks the same as none
        raise AppError("not_found", "Meal not found", 404)
    day = log.logged_on
    session.delete(log)
    session.flush()
    rebuild_summary(session, user, day)
    session.commit()


# ---------------------------------------------------------------- summaries


def rebuild_summary(session: Session, user: User, day: date) -> None:
    """Recount one day from its meal logs (section 4: rebuilt whenever a meal log changes)."""
    logs = list(
        session.scalars(select(MealLog).where(MealLog.user_id == user.id, MealLog.logged_on == day))
    )
    session.execute(
        delete(DailySummary).where(DailySummary.user_id == user.id, DailySummary.date == day)
    )
    if not logs:
        return
    session.add(
        DailySummary(
            user_id=user.id,
            date=day,
            kcal=sum((m.kcal for m in logs), Decimal(0)),
            carbs_g=sum((m.carbs_g for m in logs), Decimal(0)),
            sugar_g=sum((m.sugar_g for m in logs), Decimal(0)),
            meals_count=len(logs),
            green_count=sum(m.verdict == "green" for m in logs),
            yellow_count=sum(m.verdict == "yellow" for m in logs),
            red_count=sum(m.verdict == "red" for m in logs),
        )
    )


def _summary_out(day: date, row: DailySummary | None, targets) -> DaySummaryOut:
    kcal = row.kcal if row else Decimal(0)
    carbs = row.carbs_g if row else Decimal(0)
    return DaySummaryOut(
        date=day,
        kcal=int(whole(kcal)),
        carbs_g=int(whole(carbs)),
        sugar_g=int(whole(row.sugar_g)) if row else 0,
        meals_count=row.meals_count if row else 0,
        green_count=row.green_count if row else 0,
        yellow_count=row.yellow_count if row else 0,
        red_count=row.red_count if row else 0,
        kcal_target=None if targets is None else int(targets.kcal_day),
        carbs_target=None if targets is None else int(targets.carbs_g_day),
        sugar_target=None if targets is None else int(targets.sugar_g_day),
        kcal_left=None if targets is None else int(whole(targets.kcal_day - kcal)),
        carbs_left=None if targets is None else int(whole(targets.carbs_g_day - carbs)),
    )


def _summaries(session: Session, user: User, start: date, end: date) -> dict[date, DailySummary]:
    rows = session.scalars(
        select(DailySummary).where(
            DailySummary.user_id == user.id, DailySummary.date.between(start, end)
        )
    )
    return {r.date: r for r in rows}


def day_summary(session: Session, user: User, day: date | None) -> DayDetailOut:
    day = check_day(day or today())
    _, targets = _profile_and_targets(session, user)
    summary = _summary_out(day, _summaries(session, user, day, day).get(day), targets)
    meals = [meal_out(log, user, saved=True) for log in _logs(session, user, day, day)]
    return DayDetailOut(**summary.model_dump(), meals=meals)


def week_summary(session: Session, user: User, end: date | None) -> WeekOut:
    end = end or today()
    # The dashboard's weekly view asks for the week ending this Sunday (D9.4).
    if end > today() + timedelta(days=7) or end < date(2020, 1, 1):
        raise AppError("validation_error", "end_date must be within the next 7 days", 422)
    start = end - timedelta(days=6)
    _, targets = _profile_and_targets(session, user)
    rows = _summaries(session, user, start, end)
    days = [start + timedelta(days=n) for n in range(7)]
    return WeekOut(end_date=end, days=[_summary_out(d, rows.get(d), targets) for d in days])
