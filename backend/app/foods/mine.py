"""My foods: foods a user types in with their own values (DECISIONS D9.1 to D9.3).

A user's food is a row in `foods` with `owner_id` set, so every part of the app that works
with food codes (search, the phone's food cache, meal logging, scans, reports, the diary)
handles it unchanged. Only its owner can see or log it. The vision model, the seed importer,
the benchmark and the admin food list use shared foods only (`shared_only()`).
"""

import re
import uuid
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.audit import record
from app.core import clock
from app.core.errors import AppError
from app.foods.normalize import normalize
from app.models.food import Food, FoodAlias, FoodPortion
from app.models.user import User
from app.schemas.food import MyFoodIn

MAX_FOODS = 300  # active foods per user
MAX_NEW_PER_DAY = 30
MAX_KCAL_PER_100G = Decimal(950)  # pure fat is about 900 kcal per 100 g
MAX_SOLIDS_PER_100G = Decimal(105)  # carbs + protein + fat + fibre cannot outweigh the food
ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")


def shared_only():
    """Foods everyone uses: the food table the dietitian looks after."""
    return Food.owner_id.is_(None)


def visible_to(user: User):
    """Shared foods and this user's own."""
    return or_(Food.owner_id.is_(None), Food.owner_id == user.id)


def energy_from_parts(carbs, protein, fat, fiber) -> Decimal:
    return 4 * Decimal(carbs) + 4 * Decimal(protein) + 9 * Decimal(fat) + 2 * Decimal(fiber)


def _per_100(value: Decimal, grams: Decimal) -> Decimal:
    return (value * 100 / grams).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _unit_code(serving_name: str) -> str:
    code = re.sub(r"[^a-z0-9]+", "_", serving_name.lower()).strip("_")[:32]
    return code or "serving"


def _check_values(body: MyFoodIn) -> None:
    per_kcal = _per_100(body.kcal, body.grams)
    solids = _per_100(body.carbs_g + body.protein_g + body.fat_g + body.fiber_g, body.grams)
    if per_kcal > MAX_KCAL_PER_100G or solids > MAX_SOLIDS_PER_100G:
        raise AppError(
            "values_too_high_for_weight",
            "These values are too high for the weight given. Check the weight in grams.",
            422,
        )
    parts = energy_from_parts(body.carbs_g, body.protein_g, body.fat_g, body.fiber_g)
    # The app warns at a small difference; the server refuses only values that cannot be right.
    if abs(parts - body.kcal) > max(body.kcal / 2, Decimal(60)):
        raise AppError(
            "values_do_not_add_up",
            "The calories do not match the carbs, protein and fat. Check the numbers.",
            422,
        )


def create_my_food(session: Session, user: User, body: MyFoodIn) -> Food:
    _check_values(body)
    norm = normalize(body.name)
    if not norm:
        raise AppError("validation_error", "The name needs at least one letter or digit", 422)
    count = session.scalar(
        select(func.count()).where(Food.owner_id == user.id, Food.active.is_(True))
    )
    if count >= MAX_FOODS:
        raise AppError("too_many_foods", f"You can keep up to {MAX_FOODS} of your own foods.", 409)
    since = clock.now() - timedelta(days=1)
    recent = session.scalar(
        select(func.count()).where(Food.owner_id == user.id, Food.created_at >= since)
    )
    if recent >= MAX_NEW_PER_DAY:
        raise AppError("rate_limited", "Too many new foods today. Try again tomorrow.", 429)

    grams = body.grams
    unit_grams = (grams / body.serving_count).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if unit_grams <= 0:
        raise AppError("validation_error", "One serving must weigh at least 0.1 g", 422)
    food = Food(
        id=uuid.uuid4(),
        code=f"my_{uuid.uuid4().hex[:12]}",
        name_en=body.name,
        name_ur=body.name,
        name_roman=body.name,
        category=body.category,
        kcal_100g=_per_100(body.kcal, grams),
        carbs_100g=_per_100(body.carbs_g, grams),
        sugar_100g=_per_100(body.sugar_g, grams),
        fiber_100g=_per_100(body.fiber_g, grams),
        protein_100g=_per_100(body.protein_g, grams),
        fat_100g=_per_100(body.fat_g, grams),
        sodium_mg_100g=Decimal(0),
        fat_adjustable=False,
        is_fallback=False,
        data_source="entered by the user",
        verified=False,
        active=True,
        owner_id=user.id,
        shared_with_dietitian=body.share_with_dietitian,
    )
    if food.sugar_100g > food.carbs_100g:  # rounding
        food.sugar_100g = food.carbs_100g
    food.portions = [
        FoodPortion(
            unit=_unit_code(body.serving_name),
            label_en=body.serving_name,
            label_ur=body.serving_name,
            label_roman=body.serving_name,
            grams=unit_grams,
            is_default=True,
        )
    ]
    food.aliases = [
        FoodAlias(
            alias=body.name,
            alias_norm=norm[:120],
            language="ur" if ARABIC.search(body.name) else "en",
        )
    ]
    session.add(food)
    record(session, "my_food_added", user.id, {"shared": body.share_with_dietitian})
    session.commit()
    return my_food(session, user, food.code)


def my_food(session: Session, user: User, code: str) -> Food:
    food = session.scalar(
        select(Food)
        .where(Food.code == code, Food.owner_id == user.id, Food.active.is_(True))
        .options(selectinload(Food.portions))
    )
    if food is None:
        raise AppError("not_found", "Food not found", 404)
    return food


def list_my_foods(session: Session, user: User) -> list[Food]:
    return list(
        session.scalars(
            select(Food)
            .where(Food.owner_id == user.id, Food.active.is_(True))
            .options(selectinload(Food.portions))
            .order_by(Food.name_en)
        )
    )


def remove_my_food(session: Session, user: User, code: str) -> None:
    """Hide it from the user's lists. Meals already logged with it keep it."""
    food = my_food(session, user, code)
    food.active = False
    food.updated_at = clock.now()
    session.commit()
