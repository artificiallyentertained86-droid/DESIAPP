"""Meal totals and the green / yellow / red verdict (spec section 7).

Plain, deterministic code with no AI in it. Every threshold comes from config/rules.yaml,
swaps from config/swaps.yaml and wording from config/messages.yaml.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from app.rules.config import Messages, Rules, Swaps
from app.targets.calculator import RAMADAN_MEALS, MealBudget, Targets, whole

HUNDRED = Decimal(100)
LEVEL_ORDER = {"red": 0, "yellow": 1, "info": 2}


@dataclass(frozen=True)
class FoodValues:
    """A food's values per 100 g as eaten (medium oil for fat_adjustable foods)."""

    code: str
    category: str
    kcal: Decimal
    carbs: Decimal
    sugar: Decimal
    fiber: Decimal
    protein: Decimal
    fat: Decimal
    sodium: Decimal
    fat_adjustable: bool
    verified: bool


@dataclass(frozen=True)
class MealItem:
    food: FoodValues
    grams: Decimal
    fat_level: str | None = None  # low | medium | high; only used for fat_adjustable foods
    uncertain: bool = False  # low-confidence scan item or unsure portion (section 7)


@dataclass(frozen=True)
class ItemNutrients:
    item: MealItem
    fat_level: str | None
    kcal: Decimal
    carbs_g: Decimal
    sugar_g: Decimal
    fiber_g: Decimal
    protein_g: Decimal
    fat_g: Decimal
    sodium_mg: Decimal


@dataclass(frozen=True)
class MealTotals:
    kcal: Decimal
    carbs_g: Decimal
    sugar_g: Decimal
    fiber_g: Decimal
    protein_g: Decimal
    fat_g: Decimal
    sodium_mg: Decimal
    checked_sugar_g: Decimal  # sugar from the categories the sugar rule checks
    categories: frozenset[str]
    fat_levels: frozenset[str]
    is_estimate: bool
    items: tuple[ItemNutrients, ...]


@dataclass(frozen=True)
class DaySoFar:
    """What the user has already logged today, not counting this meal."""

    kcal: Decimal
    carbs_g: Decimal


@dataclass(frozen=True)
class Reason:
    code: str
    level: str  # red | yellow | info
    params: dict[str, int]
    severity: Decimal = Decimal(0)  # how far past its limit, for ordering


@dataclass(frozen=True)
class Judgement:
    verdict: str  # green | yellow | red
    reasons: tuple[Reason, ...]
    swap_id: str | None
    judged_kcal: Decimal
    judged_carbs_g: Decimal
    kcal_range: tuple[int, int] | None
    carbs_range: tuple[int, int] | None
    sugar_limit_g: Decimal
    fibre_credit: bool
    is_estimate: bool
    notes: tuple[str, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------- totals


def item_nutrients(item: MealItem, rules: Rules) -> ItemNutrients:
    f, factor = item.food, item.grams / HUNDRED
    level = (item.fat_level or "medium") if f.fat_adjustable else None
    fat_change = rules.oil.fat_g_per_100g_change[level] if level else Decimal(0)
    fat_100 = max(Decimal(0), f.fat + fat_change)
    kcal_100 = max(Decimal(0), f.kcal + 9 * (fat_100 - f.fat))
    return ItemNutrients(
        item=item,
        fat_level=level,
        kcal=kcal_100 * factor,
        carbs_g=f.carbs * factor,
        sugar_g=f.sugar * factor,
        fiber_g=f.fiber * factor,
        protein_g=f.protein * factor,
        fat_g=fat_100 * factor,
        sodium_mg=f.sodium * factor,
    )


def meal_totals(items: list[MealItem], rules: Rules) -> MealTotals:
    parts = tuple(item_nutrients(i, rules) for i in items)
    checked = set(rules.verdict.sugar_categories)

    def total(name: str) -> Decimal:
        return sum((getattr(p, name) for p in parts), Decimal(0))

    return MealTotals(
        kcal=total("kcal"),
        carbs_g=total("carbs_g"),
        sugar_g=total("sugar_g"),
        fiber_g=total("fiber_g"),
        protein_g=total("protein_g"),
        fat_g=total("fat_g"),
        sodium_mg=total("sodium_mg"),
        checked_sugar_g=sum(
            (p.sugar_g for p in parts if p.item.food.category in checked), Decimal(0)
        ),
        categories=frozenset(p.item.food.category for p in parts),
        fat_levels=frozenset(p.fat_level for p in parts if p.fat_level),
        is_estimate=any(i.uncertain for i in items),
        items=parts,
    )


# ---------------------------------------------------------------- verdict


def _pct(value: Decimal, of: Decimal) -> Decimal:
    return value / of * HUNDRED if of > 0 else (Decimal(0) if value == 0 else Decimal("1e9"))


def judge(
    totals: MealTotals,
    budget: MealBudget,
    targets: Targets,
    day: DaySoFar,
    rules: Rules,
    swaps: Swaps,
    *,
    uses_insulin: bool,
) -> Judgement:
    v = rules.verdict

    # Uncertainty: judge on the high end, never kinder (section 7).
    scale = v.uncertainty_multiplier if totals.is_estimate else Decimal(1)
    kcal, carbs = totals.kcal * scale, totals.carbs_g * scale

    fibre_credit = totals.fiber_g >= v.fibre_credit_min_g
    credit = (HUNDRED + v.fibre_credit_pct) / HUNDRED if fibre_credit else Decimal(1)
    carb_yellow, carb_red = v.meal_yellow_above_pct * credit, v.meal_red_above_pct * credit

    carbs_pct, kcal_pct = _pct(carbs, budget.carbs_g), _pct(kcal, budget.kcal)
    day_carbs, day_kcal = day.carbs_g + carbs, day.kcal + kcal
    day_limit = v.day_red_above_pct / HUNDRED
    remaining_carbs = targets.carbs_g_day - day.carbs_g
    sugar_limit = budget.kcal * v.sugar_pct_of_meal_kcal / HUNDRED / 4
    sugar_pct = _pct(totals.checked_sugar_g, sugar_limit)

    reasons: list[Reason] = []

    def add(code: str, level: str, severity: Decimal, **params: Decimal) -> None:
        reasons.append(Reason(code, level, {k: int(whole(p)) for k, p in params.items()}, severity))

    carbs_over = dict(carbs=carbs, over=carbs - budget.carbs_g)
    kcal_over = dict(kcal=kcal, over=kcal - budget.kcal)
    if carbs_pct > carb_red:
        add("carbs_over_meal", "red", carbs_pct / carb_red, **carbs_over)
    elif carbs_pct > carb_yellow:
        add("carbs_over_meal", "yellow", carbs_pct / carb_yellow, **carbs_over)

    if kcal_pct > v.meal_red_above_pct:
        add("kcal_over_meal", "red", kcal_pct / v.meal_red_above_pct, **kcal_over)
    elif kcal_pct > v.meal_yellow_above_pct:
        add("kcal_over_meal", "yellow", kcal_pct / v.meal_yellow_above_pct, **kcal_over)

    if day_carbs > targets.carbs_g_day * day_limit:
        add("day_carbs_over", "red", day_carbs / (targets.carbs_g_day * day_limit),
            day_total=day_carbs, over=day_carbs - targets.carbs_g_day)  # fmt: skip
    elif carbs > 0 and carbs >= remaining_carbs:
        add("day_carbs_used_up", "yellow", Decimal(1), remaining=max(Decimal(0), remaining_carbs))

    if day_kcal > targets.kcal_day * day_limit:
        add("day_kcal_over", "red", day_kcal / (targets.kcal_day * day_limit),
            day_total=day_kcal, over=day_kcal - targets.kcal_day)  # fmt: skip

    sugar_failed = sugar_pct > HUNDRED
    if sugar_pct > v.sugar_red_above_pct:
        add("sugar_over", "red", sugar_pct / v.sugar_red_above_pct,
            sugar=totals.checked_sugar_g, limit=sugar_limit)  # fmt: skip
    elif sugar_failed:
        add("sugar_over", "yellow", sugar_pct / HUNDRED,
            sugar=totals.checked_sugar_g, limit=sugar_limit)  # fmt: skip

    if any(r.level == "red" for r in reasons):
        verdict = "red"
    elif reasons:
        verdict = "yellow"
    else:
        verdict = "green"
        add("within_target", "info", Decimal(0), carbs=carbs, budget=budget.carbs_g)

    ordered = sorted(reasons, key=lambda r: (LEVEL_ORDER[r.level], -r.severity))[:2]

    swap_id = None
    if verdict != "green":
        swap_id = _pick_swap(
            swaps, totals, budget.meal_type, _pct(carbs, budget.carbs_g), kcal_pct, sugar_failed
        )

    notes = []
    if totals.is_estimate:
        notes.append("estimate")
    if uses_insulin:
        notes.append("insulin")
        if totals.carbs_g < v.hypo_help_carbs_below_g:
            notes.append("hypo_help")
    if budget.meal_type in RAMADAN_MEALS:
        notes.append("ramadan")  # section 10: the fixed fasting note
    notes.append("footer")

    return Judgement(
        verdict=verdict,
        reasons=tuple(ordered),
        swap_id=swap_id,
        judged_kcal=kcal,
        judged_carbs_g=carbs,
        kcal_range=(int(whole(totals.kcal)), int(whole(kcal))) if totals.is_estimate else None,
        carbs_range=(
            (int(whole(totals.carbs_g)), int(whole(carbs))) if totals.is_estimate else None
        ),
        sugar_limit_g=sugar_limit,
        fibre_credit=fibre_credit,
        is_estimate=totals.is_estimate,
        notes=tuple(notes),
    )


def _pick_swap(
    swaps: Swaps,
    totals: MealTotals,
    meal_type: str,
    carbs_pct: Decimal,
    kcal_pct: Decimal,
    sugar_failed: bool,
) -> str | None:
    """The first swap whose trigger matches (section 7)."""
    foods = {part.item.food.code for part in totals.items}
    for swap in swaps.swaps:
        t = swap.trigger
        if t.meal_type is not None and t.meal_type != meal_type:
            continue
        if t.food is not None and t.food not in foods:
            continue
        if t.category is not None and t.category not in totals.categories:
            continue
        if t.carbs_over_pct is not None and not carbs_pct > t.carbs_over_pct:
            continue
        if t.kcal_over_pct is not None and not kcal_pct > t.kcal_over_pct:
            continue
        if t.sugar_rule_failed is not None and t.sugar_rule_failed != sugar_failed:
            continue
        if t.fat_level is not None and t.fat_level not in totals.fat_levels:
            continue
        return swap.id
    return None


# ---------------------------------------------------------------- wording


def render_reasons(reasons, meal_type: str, lang: str, messages: Messages) -> list[str]:
    """Fill the reason templates in the user's language (section 10). `reasons` holds Reason
    objects or stored dicts with `code` and `params`."""
    meal = messages.meal_names[meal_type].get(lang)
    out = []
    for r in reasons:
        code, params = (r.code, r.params) if isinstance(r, Reason) else (r["code"], r["params"])
        out.append(messages.reasons[code].get(lang).format(meal=meal, **params))
    return out


def render_swap(swap_id: str | None, lang: str, swaps: Swaps) -> str | None:
    if swap_id is None:
        return None
    for swap in swaps.swaps:
        if swap.id == swap_id:
            return swap.get(lang)
    return None


def render_notes(notes, lang: str, messages: Messages) -> list[str]:
    return [messages.notes[n].get(lang) for n in notes]
