"""Turns the model's answer into a draft for the confirm screen (spec section 6, steps 1 to 6).

The model's output is untrusted: it is validated against schemas/vision_response.json,
every food id is checked against the food table, and its own words never reach the user.
"""

import json
import logging
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from jsonschema import Draft202012Validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.foods.mine import shared_only
from app.models.food import Food
from app.models.meal import Scan, ScanItem
from app.rules.config import Rules, get_rules
from app.vision.client import AllowedFood, VisionClient, response_schema

logger = logging.getLogger("desiplate.vision")

MIN_GRAMS, MAX_GRAMS = Decimal(5), Decimal(1500)  # outside this the item is flagged (step 4)
HARD_MAX_GRAMS = Decimal(2000)  # never store more than this for one item
DEFAULT_FALLBACK_CATEGORY = "meat_curries"  # D4.4


@dataclass
class DraftItem:
    food: Food
    grams: Decimal
    portion_unit: str | None
    portion_count: Decimal | None
    fat_level: str | None
    confidence: Decimal
    is_unknown: bool
    detected_name: str | None
    flag_reasons: list[str] = field(default_factory=list)


def is_valid(raw) -> bool:
    return isinstance(raw, dict) and Draft202012Validator(response_schema()).is_valid(raw)


def _active_foods(session: Session) -> list[Food]:
    return list(
        session.scalars(
            select(Food)
            .where(Food.active.is_(True), shared_only())
            .options(selectinload(Food.portions))
        )
    )


def allowed_foods(session: Session) -> list[AllowedFood]:
    """The list the model may choose from: active foods, without the fallback rows."""
    return [
        AllowedFood(f.code, f.name_en, f.name_roman, tuple(p.unit for p in f.portions))
        for f in sorted(_active_foods(session), key=lambda f: (f.category, f.code))
        if not f.is_fallback
    ]


def build_draft(session: Session, answer: dict, rules: Rules) -> list[DraftItem]:
    foods = {f.code: f for f in _active_foods(session)}
    fallbacks = {f.category: f for f in foods.values() if f.is_fallback}
    low_confidence = rules.verdict.low_confidence_below
    draft = []

    for item in answer.get("items", []):
        flags: list[str] = []
        food = foods.get(item["food_id"])
        unknown = food is None or food.is_fallback
        if unknown:  # step 5: unknown or invalid id -> the category's fallback row
            food = fallbacks.get(item.get("category") or "", fallbacks[DEFAULT_FALLBACK_CATEGORY])
            flags.append("not_recognised")

        # Step 3: portion unit x count, else the model's grams, else the default portion.
        count = Decimal(str(item["portion_count"]))
        portion = next((p for p in food.portions if p.unit == item["portion_unit"]), None)
        estimate = item.get("grams_estimate")
        if portion is not None:
            grams, unit = portion.grams * count, portion.unit
        elif estimate:
            grams, unit, count = Decimal(str(estimate)), None, None
        else:
            default = next(p for p in food.portions if p.is_default)
            grams, unit = default.grams * count, default.unit

        # Step 4: flags.
        confidence = Decimal(str(item["confidence"]))
        if confidence < low_confidence:
            flags.append("low_confidence")
        if item["size_confidence"] == "low":
            flags.append("size_uncertain")
        if not (MIN_GRAMS <= grams <= MAX_GRAMS):
            flags.append("unusual_amount")
        grams = min(max(grams, Decimal(1)), HARD_MAX_GRAMS)

        draft.append(
            DraftItem(
                food=food,
                grams=grams.quantize(Decimal("0.1")),
                portion_unit=unit,
                portion_count=count,
                fat_level=item.get("fat_level") if food.fat_adjustable else None,
                confidence=confidence,
                is_unknown=unknown,
                detected_name=item.get("detected_name") or item.get("description"),
                flag_reasons=flags,
            )
        )
    return draft


def _json_safe(raw) -> object:
    try:
        json.dumps(raw)
        return raw
    except (TypeError, ValueError):
        return {"unreadable": str(raw)[:2000]}


def analyze_scan(session: Session, scan_id: uuid.UUID, image: bytes, client: VisionClient) -> None:
    """The background job for one scan: call the model (one retry), then store the draft."""
    scan = session.get(Scan, scan_id)
    foods = allowed_foods(session)
    attempts: list[object] = []
    answer = None

    for _ in range(2):  # step 1: validate; retry once
        try:
            reply = client.analyze(image, foods)
        except Exception:
            logger.exception("Vision model call failed for scan %s", scan_id)
            scan.status, scan.error_code = "failed", "model_unavailable"
            scan.raw_model_json = {"attempts": attempts}
            session.commit()
            return
        scan.model_name = reply.model_name[:100]
        attempts.append(_json_safe(reply.raw))
        if is_valid(reply.raw):
            answer = reply.raw
            break
    scan.raw_model_json = {"attempts": attempts}

    if answer is None:
        scan.status, scan.error_code = "needs_manual_entry", "invalid_model_output"
        session.commit()
        return

    scan.not_food = bool(answer["not_food"])
    draft = [] if scan.not_food else build_draft(session, answer, get_rules())
    scan.items = [
        ScanItem(
            food_id=d.food.id,
            food=d.food,
            position=n,
            detected_name=(d.detected_name or "")[:120] or None,
            grams=d.grams,
            portion_unit=d.portion_unit,
            portion_count=d.portion_count,
            fat_level=d.fat_level,
            confidence=d.confidence,
            is_unknown=d.is_unknown,
            flagged=bool(d.flag_reasons),
            flag_reasons=d.flag_reasons,
        )
        for n, d in enumerate(draft)
    ]
    scan.status = "ready"
    session.commit()
