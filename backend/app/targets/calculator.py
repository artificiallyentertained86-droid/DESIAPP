"""Daily targets, meal budgets and eligibility (spec sections 7, 10 and 11).

Plain code with no AI in it. Every number comes from config/rules.yaml.
"""

from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal

from app.rules.config import Rules

MALE_S, FEMALE_S = Decimal(5), Decimal(-161)
NOT_SET_UP_MESSAGE = "This app is not set up for you yet. Please ask your doctor for a meal plan"
FLOOR_MESSAGE = (
    "Your calorie target is set to the safe minimum. Ask your doctor or dietitian for a plan."
)
RAMADAN_MEALS = ("suhoor", "iftar", "night_snack")


def whole(value: Decimal) -> Decimal:
    """Round to a whole number, half up (DECISIONS D2.13)."""
    return value.quantize(Decimal(1), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Person:
    age: int
    sex: str  # male | female
    weight_kg: Decimal
    height_cm: Decimal
    activity_level: str
    goal: str


@dataclass(frozen=True)
class Targets:
    kcal_day: Decimal
    carbs_g_day: Decimal
    sugar_g_day: Decimal
    fat_g_day: Decimal
    fiber_g_day: Decimal
    sodium_mg_day: Decimal
    carbs_g_meal_max: Decimal | None = None


@dataclass(frozen=True)
class Warning:
    code: str
    message: str


@dataclass(frozen=True)
class TargetResult:
    bmr: Decimal
    formula_kcal: Decimal
    targets: Targets
    floor_applied: bool
    clinician_fields: tuple[str, ...]
    warnings: tuple[Warning, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class MealBudget:
    meal_type: str
    share_pct: Decimal
    kcal: Decimal
    carbs_g: Decimal


@dataclass(frozen=True)
class Eligibility:
    eligible: bool
    reason: str | None = None  # under_18 | pregnant
    message: str | None = None


def bmr_mifflin_st_jeor(p: Person) -> Decimal:
    s = MALE_S if p.sex == "male" else FEMALE_S
    return 10 * p.weight_kg + Decimal("6.25") * p.height_cm - 5 * p.age + s


def calculate_targets(
    person: Person, rules: Rules, clinician: dict[str, Decimal] | None = None
) -> TargetResult:
    """Calculated targets, with any clinician value replacing its own field (section 7).

    Carbs, sugar, fat and fibre follow the effective daily calories, so a clinician's
    calorie target flows into them unless they were set too.
    """
    clinician = {k: v for k, v in (clinician or {}).items() if v is not None}
    r = rules.targets

    bmr = bmr_mifflin_st_jeor(person)
    formula = bmr * r.activity_factors[person.activity_level] + r.goal_adjust_kcal[person.goal]
    floor = r.floor_kcal[person.sex]
    floor_applied = "kcal_day" not in clinician and whole(formula) < floor
    calculated_kcal = floor if floor_applied else whole(formula)

    kcal = clinician.get("kcal_day", calculated_kcal)
    targets = Targets(
        kcal_day=whole(kcal),
        carbs_g_day=whole(kcal * r.carbs_pct_kcal / 100 / 4),
        sugar_g_day=whole(kcal * r.sugar_pct_kcal / 100 / 4),
        fat_g_day=whole(kcal * r.fat_pct_kcal / 100 / 9),
        fiber_g_day=whole(kcal / 1000 * r.fiber_g_per_1000_kcal),
        sodium_mg_day=whole(r.sodium_mg_max),
        carbs_g_meal_max=None,
    )
    targets = replace(targets, **{k: whole(v) for k, v in clinician.items()})

    warnings = (Warning("kcal_floor_applied", FLOOR_MESSAGE),) if floor_applied else ()
    return TargetResult(
        bmr=whole(bmr),
        formula_kcal=whole(formula),
        targets=targets,
        floor_applied=floor_applied,
        clinician_fields=tuple(sorted(clinician)),
        warnings=warnings,
    )


def meal_budget(targets: Targets, meal_type: str, rules: Rules) -> MealBudget:
    """The share of the day's calories and carbs for one meal (normal or Ramadan slots)."""
    shares = rules.meal_shares.ramadan if meal_type in RAMADAN_MEALS else rules.meal_shares.normal
    if meal_type not in shares:
        raise ValueError(f"unknown meal type: {meal_type}")
    share = shares[meal_type]
    carbs = whole(targets.carbs_g_day * share / 100)
    if targets.carbs_g_meal_max is not None:
        carbs = min(carbs, targets.carbs_g_meal_max)
    return MealBudget(
        meal_type=meal_type,
        share_pct=share,
        kcal=whole(targets.kcal_day * share / 100),
        carbs_g=carbs,
    )


def age_from_birth_year(birth_year: int, year: int) -> int:
    return year - birth_year


def check_eligibility(
    *, birth_year: int, is_pregnant: bool, diabetes_type: str, year: int, rules: Rules
) -> Eligibility:
    """Under-18 and pregnant users get no targets or verdicts (section 11).

    Only the birth year is known, so the youngest possible age is used (DECISIONS D2.9).
    """
    youngest_age = age_from_birth_year(birth_year, year) - 1
    if youngest_age < rules.eligibility.min_age:
        return Eligibility(False, "under_18", NOT_SET_UP_MESSAGE)
    if is_pregnant or diabetes_type == "gestational":
        return Eligibility(False, "pregnant", NOT_SET_UP_MESSAGE)
    return Eligibility(True)
