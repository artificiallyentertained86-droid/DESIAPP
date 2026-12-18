"""Daily targets and meal budgets (spec sections 7 and 12). Written before the calculator."""

from decimal import Decimal

import pytest
import yaml

from app.rules.config import get_rules, load_rules
from app.targets.calculator import (
    Person,
    calculate_targets,
    check_eligibility,
    meal_budget,
)

RULES = get_rules()


def person(**overrides) -> Person:
    base = dict(
        age=40,
        sex="male",
        weight_kg=Decimal(80),
        height_cm=Decimal(175),
        activity_level="moderate",
        goal="maintain",
    )
    return Person(**{**base, **overrides})


# ---- Section 12: unit tests table ----


def test_maintain_moderate_activity():
    """Male, 40 y, 80 kg, 175 cm, moderate, maintain."""
    result = calculate_targets(person(), RULES)
    t = result.targets
    assert result.bmr == 1699
    assert t.kcal_day == 2633
    assert t.carbs_g_day == 296
    assert t.sugar_g_day == 66
    assert t.fiber_g_day == 37
    assert result.floor_applied is False

    lunch = meal_budget(t, "lunch", RULES)
    assert lunch.kcal == 790
    assert lunch.carbs_g == 89


def test_weight_loss():
    """Female, 50 y, 70 kg, 160 cm, light, lose."""
    result = calculate_targets(
        person(age=50, sex="female", weight_kg=Decimal(70), height_cm=Decimal(160),
               activity_level="light", goal="lose"),
        RULES,
    )  # fmt: skip
    assert result.bmr == 1289
    assert result.targets.kcal_day == 1272
    assert result.targets.carbs_g_day == 143
    assert result.floor_applied is False


def test_safety_floor():
    """Female, 60 y, 50 kg, 150 cm, sedentary, lose: formula 672 kcal, app uses 1200."""
    result = calculate_targets(
        person(age=60, sex="female", weight_kg=Decimal(50), height_cm=Decimal(150),
               activity_level="sedentary", goal="lose"),
        RULES,
    )  # fmt: skip
    assert result.formula_kcal == 672
    assert result.targets.kcal_day == 1200
    assert result.floor_applied is True
    assert "kcal_floor_applied" in [w.code for w in result.warnings]
    assert "doctor or dietitian" in result.warnings[0].message


def test_male_floor_is_1500():
    result = calculate_targets(
        person(age=70, weight_kg=Decimal(45), height_cm=Decimal(150), activity_level="sedentary",
               goal="lose"),
        RULES,
    )  # fmt: skip
    assert result.targets.kcal_day == 1500
    assert result.floor_applied is True


def test_clinician_override_replaces_only_that_field():
    """A clinician carb target of 150 g: carbs are 150 g, other targets stay calculated."""
    calculated = calculate_targets(person(), RULES)
    result = calculate_targets(person(), RULES, clinician={"carbs_g_day": Decimal(150)})
    assert result.targets.carbs_g_day == 150
    assert result.targets.kcal_day == calculated.targets.kcal_day
    assert result.targets.sugar_g_day == calculated.targets.sugar_g_day
    assert result.targets.fiber_g_day == calculated.targets.fiber_g_day
    assert result.clinician_fields == ("carbs_g_day",)


# ---- Further rules from section 7 ----


def test_fat_and_sodium_defaults():
    t = calculate_targets(person(), RULES).targets
    assert t.fat_g_day == 88  # 2633 x 30% / 9 = 87.8
    assert t.sodium_mg_day == 2000
    assert t.carbs_g_meal_max is None


def test_goal_gain_adds_300():
    maintain = calculate_targets(person(), RULES).targets.kcal_day
    gain = calculate_targets(person(goal="gain"), RULES).targets.kcal_day
    assert gain - maintain == 300


@pytest.mark.parametrize(
    ("level", "factor"),
    [("sedentary", "1.2"), ("light", "1.375"), ("moderate", "1.55"), ("active", "1.725")],
)
def test_activity_factors(level, factor):
    kcal = calculate_targets(person(activity_level=level), RULES).targets.kcal_day
    assert kcal == (Decimal("1698.75") * Decimal(factor)).quantize(Decimal(1), "ROUND_HALF_UP")


def test_clinician_calories_flow_into_derived_targets():
    """Carbs, sugar, fat and fibre follow the clinician's calories unless set themselves."""
    t = calculate_targets(person(), RULES, clinician={"kcal_day": Decimal(1800)}).targets
    assert t.kcal_day == 1800
    assert t.carbs_g_day == 203  # 1800 x 45% / 4 = 202.5
    assert t.sugar_g_day == 45
    assert t.fiber_g_day == 25  # 1800 / 1000 x 14 = 25.2


def test_clinician_calories_may_go_below_floor():
    result = calculate_targets(person(sex="female"), RULES, clinician={"kcal_day": Decimal(1000)})
    assert result.targets.kcal_day == 1000
    assert result.floor_applied is False


def test_meal_budgets_follow_shares_and_add_up_to_the_day():
    t = calculate_targets(person(), RULES).targets
    shares = {m: meal_budget(t, m, RULES).kcal for m in ("breakfast", "lunch", "dinner", "snack")}
    assert shares == {"breakfast": 658, "lunch": 790, "dinner": 790, "snack": 395}
    assert abs(sum(shares.values()) - t.kcal_day) <= 2  # rounding only


def test_ramadan_meal_budgets():
    t = calculate_targets(person(), RULES).targets
    assert meal_budget(t, "suhoor", RULES).kcal == 790  # 30%
    assert meal_budget(t, "iftar", RULES).kcal == 1185  # 45%
    assert meal_budget(t, "night_snack", RULES).kcal == 658  # 25%


def test_meal_carb_cap_from_clinician():
    t = calculate_targets(person(), RULES, clinician={"carbs_g_meal_max": Decimal(60)}).targets
    assert meal_budget(t, "lunch", RULES).carbs_g == 60  # 89 capped at 60
    assert meal_budget(t, "snack", RULES).carbs_g == 44  # 44 already under the cap


# ---- Eligibility (section 11) ----


@pytest.mark.parametrize(
    ("birth_year", "pregnant", "diabetes", "eligible", "reason"),
    [
        (1986, False, "type2", True, None),
        (2008, False, "type2", False, "under_18"),  # 18 by year in 2026, may still be 17
        (2007, False, "type2", True, None),
        (2015, False, "type1", False, "under_18"),
        (1995, True, "type2", False, "pregnant"),
        (1995, False, "gestational", False, "pregnant"),
    ],
)
def test_eligibility(birth_year, pregnant, diabetes, eligible, reason):
    result = check_eligibility(
        birth_year=birth_year, is_pregnant=pregnant, diabetes_type=diabetes, year=2026, rules=RULES
    )
    assert result.eligible is eligible
    assert result.reason == reason
    if not eligible:
        assert result.message == (
            "This app is not set up for you yet. Please ask your doctor for a meal plan"
        )


# ---- Config, not code ----


def test_changing_config_changes_the_result(tmp_path):
    raw = yaml.safe_load((get_rules_path()).read_text(encoding="utf-8"))
    raw["targets"]["carbs_pct_kcal"] = 40
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    t = calculate_targets(person(), load_rules(path)).targets
    assert t.carbs_g_day == 263  # 2633 x 40% / 4


def test_config_rejects_shares_not_adding_to_100(tmp_path):
    raw = yaml.safe_load(get_rules_path().read_text(encoding="utf-8"))
    raw["meal_shares"]["normal"]["lunch"] = 40
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="must add up to 100"):
        load_rules(path)


def test_shipped_rules_are_marked_draft():
    """Draft until a clinician signs them off (open question Q2)."""
    assert RULES.status == "draft"
    assert RULES.version


def get_rules_path():
    from app.core.config import get_settings

    return get_settings().config_dir / "rules.yaml"
