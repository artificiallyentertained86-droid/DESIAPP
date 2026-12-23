"""Profile and targets for a user: eligibility, calculation, clinician overrides, storage."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record
from app.calendar import hijri
from app.core import clock
from app.core.errors import AppError
from app.models.user import Profile, Target, User
from app.rules.config import CLINICIAN_FIELDS, Rules, get_rules
from app.schemas.me import (
    ClinicianTargetsIn,
    EligibilityOut,
    MealBudgetOut,
    MeOut,
    ProfileIn,
    ProfileOut,
    SettingsIn,
    SettingsOut,
    TargetsOut,
    WarningOut,
    user_out,
)
from app.targets.calculator import (
    Eligibility,
    Person,
    TargetResult,
    age_from_birth_year,
    calculate_targets,
    check_eligibility,
    meal_budget,
)

NORMAL_MEALS = ("breakfast", "lunch", "dinner", "snack")
RAMADAN_MEALS = ("suhoor", "iftar", "night_snack")


def _profile(session: Session, user: User) -> Profile | None:
    return session.scalar(select(Profile).where(Profile.user_id == user.id))


def _target_row(session: Session, user: User) -> Target | None:
    return session.scalar(select(Target).where(Target.user_id == user.id))


def clinician_values(row: Target | None) -> dict[str, Decimal]:
    if row is None:
        return {}
    return {name: getattr(row, name) for name in row.clinician_fields}


def eligibility_of(profile: Profile, rules: Rules) -> Eligibility:
    return check_eligibility(
        birth_year=profile.birth_year,
        is_pregnant=profile.is_pregnant,
        diabetes_type=profile.diabetes_type,
        year=clock.now().year,
        rules=rules,
    )


def person_of(profile: Profile) -> Person:
    return Person(
        age=age_from_birth_year(profile.birth_year, clock.now().year),
        sex=profile.sex,
        weight_kg=profile.weight_kg,
        height_cm=profile.height_cm,
        activity_level=profile.activity_level,
        goal=profile.goal,
    )


def compute(profile: Profile, row: Target | None, rules: Rules) -> TargetResult:
    return calculate_targets(person_of(profile), rules, clinician=clinician_values(row))


def _store(session: Session, user: User, row: Target | None, result: TargetResult) -> Target:
    if row is None:
        row = Target(user_id=user.id)
        session.add(row)
    t = result.targets
    row.kcal_day = t.kcal_day
    row.carbs_g_day = t.carbs_g_day
    row.sugar_g_day = t.sugar_g_day
    row.fat_g_day = t.fat_g_day
    row.fiber_g_day = t.fiber_g_day
    row.sodium_mg_day = t.sodium_mg_day
    row.carbs_g_meal_max = t.carbs_g_meal_max
    row.clinician_fields = list(result.clinician_fields)
    row.source = "clinician" if result.clinician_fields else "calculated"
    return row


def save_profile(session: Session, user: User, body: ProfileIn) -> None:
    """Save the profile and recalculate targets, keeping any clinician values (section 8)."""
    rules = get_rules()
    profile = _profile(session, user) or Profile(user_id=user.id)
    for name in ProfileIn.model_fields:
        if name != "language":
            setattr(profile, name, getattr(body, name))
    session.add(profile)
    if body.language:
        user.language = body.language
    if eligibility_of(profile, rules).eligible:
        row = _target_row(session, user)
        _store(session, user, row, compute(profile, row, rules))
    session.commit()


def save_clinician_targets(session: Session, user: User, body: ClinicianTargetsIn) -> None:
    rules = get_rules()
    profile = _profile(session, user)
    if profile is None:
        raise AppError("profile_required", "Set up your profile first.", 409)
    if not eligibility_of(profile, rules).eligible:
        raise AppError("not_eligible", "Targets are not available for this profile.", 409)

    new_values = {
        name: getattr(body, name) for name in CLINICIAN_FIELDS if getattr(body, name) is not None
    }
    overlap = set(new_values) & set(body.clear)
    if overlap:
        raise AppError("validation_error", f"Cannot set and clear: {', '.join(overlap)}", 422)
    if not new_values and not body.clear:
        raise AppError("validation_error", "Send at least one value or a field to clear", 422)
    for name, value in new_values.items():
        low, high = rules.clinician_ranges[name]
        if not (low <= value <= high):
            raise AppError("validation_error", f"{name} must be between {low} and {high}", 422)

    row = _target_row(session, user)
    clinician = clinician_values(row)
    clinician.update(new_values)
    for name in body.clear:
        clinician.pop(name, None)

    _store(session, user, row, calculate_targets(person_of(profile), rules, clinician=clinician))
    record(
        session,
        "clinician_targets_changed",
        user.id,
        {"set": sorted(new_values), "cleared": sorted(body.clear)},
    )
    session.commit()


def settings_out(user: User) -> SettingsOut:
    today = hijri(meals_today())
    return SettingsOut(
        ramadan_mode=user.ramadan_mode,
        is_ramadan=today.is_ramadan,
        ramadan_prompt_due=(
            today.is_ramadan and not user.ramadan_mode and user.ramadan_prompted_year != today.year
        ),
        hijri_date=f"{today.year:04d}-{today.month:02d}-{today.day:02d}",
        calorie_period=user.calorie_period,
    )


def save_settings(session: Session, user: User, body: SettingsIn) -> None:
    if body.language is not None:
        user.language = body.language
    if body.ramadan_mode is not None or body.dismiss_ramadan_prompt:
        user.ramadan_prompted_year = hijri(meals_today()).year  # asked once a year
    if body.ramadan_mode is not None:
        user.ramadan_mode = body.ramadan_mode
    if body.calorie_period is not None:
        user.calorie_period = body.calorie_period
    session.commit()


def meals_today():
    from app.meals.service import today  # local import: meals imports this module

    return today()


def me(session: Session, user: User) -> MeOut:
    """Everything the app needs about the signed-in user, calculated fresh."""
    rules = get_rules()
    profile = _profile(session, user)
    base = dict(user=user_out(user), settings=settings_out(user), rules_version=rules.version)
    if profile is None:
        return MeOut(
            **base,
            profile=None,
            eligibility=EligibilityOut(eligible=False, reason="no_profile"),
            targets=None,
            meal_budgets=[],
            warnings=[],
        )

    profile_out = ProfileOut(
        birth_year=profile.birth_year,
        age=age_from_birth_year(profile.birth_year, clock.now().year),
        sex=profile.sex,
        height_cm=float(profile.height_cm),
        weight_kg=float(profile.weight_kg),
        activity_level=profile.activity_level,
        diabetes_type=profile.diabetes_type,
        goal=profile.goal,
        uses_insulin=profile.uses_insulin,
        is_pregnant=profile.is_pregnant,
    )
    eligibility = eligibility_of(profile, rules)
    if not eligibility.eligible:
        return MeOut(
            **base,
            profile=profile_out,
            eligibility=EligibilityOut(
                eligible=False, reason=eligibility.reason, message=eligibility.message
            ),
            targets=None,
            meal_budgets=[],
            warnings=[],
        )

    result = compute(profile, _target_row(session, user), rules)
    t = result.targets
    budgets = [meal_budget(t, m, rules) for m in NORMAL_MEALS + RAMADAN_MEALS]
    return MeOut(
        **base,
        profile=profile_out,
        eligibility=EligibilityOut(eligible=True),
        targets=TargetsOut(
            kcal_day=int(t.kcal_day),
            carbs_g_day=int(t.carbs_g_day),
            sugar_g_day=int(t.sugar_g_day),
            fat_g_day=int(t.fat_g_day),
            fiber_g_day=int(t.fiber_g_day),
            sodium_mg_day=int(t.sodium_mg_day),
            carbs_g_meal_max=None if t.carbs_g_meal_max is None else int(t.carbs_g_meal_max),
            source="clinician" if result.clinician_fields else "calculated",
            clinician_fields=list(result.clinician_fields),
            floor_applied=result.floor_applied,
        ),
        meal_budgets=[
            MealBudgetOut(
                meal_type=b.meal_type,
                share_pct=float(b.share_pct),
                kcal=int(b.kcal),
                carbs_g=int(b.carbs_g),
            )
            for b in budgets
        ],
        warnings=[WarningOut(code=w.code, message=w.message) for w in result.warnings],
    )
