"""Meal verdict rules (spec sections 7 and 12). Written before the engine.

Reference user: male, 40 y, 80 kg, 175 cm, moderate, maintain (section 12):
2633 kcal and 296 g carbs a day; lunch budget 790 kcal and 89 g carbs; lunch sugar limit 19.75 g.
"""

from dataclasses import replace
from decimal import Decimal

import pytest
import yaml

from app.rules.config import get_messages, get_rules, get_swaps, load_rules
from app.rules.engine import (
    DaySoFar,
    FoodValues,
    MealItem,
    judge,
    meal_totals,
    render_reasons,
)
from app.targets.calculator import Person, calculate_targets, meal_budget

RULES, SWAPS, MESSAGES = get_rules(), get_swaps(), get_messages()
TARGETS = calculate_targets(
    Person(age=40, sex="male", weight_kg=Decimal(80), height_cm=Decimal(175),
           activity_level="moderate", goal="maintain"),
    RULES,
).targets  # fmt: skip
LUNCH = meal_budget(TARGETS, "lunch", RULES)
EMPTY_DAY = DaySoFar(kcal=Decimal(0), carbs_g=Decimal(0))


def food(code="test", category="rice_dishes", **per100) -> FoodValues:
    """A test food. By default 100 g carbs per 100 g and nothing else, so grams = carbs."""
    values = dict(kcal=0, carbs=100, sugar=0, fiber=0, protein=0, fat=0, sodium=0)
    values.update(per100)
    return FoodValues(
        code=code,
        category=category,
        fat_adjustable=False,
        verified=True,
        **{k: Decimal(str(v)) for k, v in values.items()},
    )


def carbs_meal(carbs_g, **item) -> list[MealItem]:
    return [MealItem(food=food(), grams=Decimal(str(carbs_g)), **item)]


def run(items, budget=LUNCH, day=EMPTY_DAY, uses_insulin=False, rules=RULES):
    return judge(
        meal_totals(items, rules), budget, TARGETS, day, rules, SWAPS, uses_insulin=uses_insulin
    )


def test_reference_budget():
    assert (LUNCH.kcal, LUNCH.carbs_g, TARGETS.carbs_g_day) == (790, 89, 296)


# ---- Section 12: verdict thresholds ----


@pytest.mark.parametrize(
    ("pct", "expected"),
    [(99, "green"), (100, "green"), (101, "yellow"), (130, "yellow"), (131, "red")],
)
def test_carb_thresholds(pct, expected):
    carbs = LUNCH.carbs_g * Decimal(pct) / 100
    assert run(carbs_meal(carbs)).verdict == expected


@pytest.mark.parametrize(
    ("pct", "expected"),
    [(99, "green"), (100, "green"), (101, "yellow"), (130, "yellow"), (131, "red")],
)
def test_calorie_thresholds(pct, expected):
    kcal_only = food(carbs=0, kcal=100)  # 100 kcal per 100 g: grams = kcal
    items = [MealItem(food=kcal_only, grams=LUNCH.kcal * Decimal(pct) / 100)]
    assert run(items).verdict == expected


# ---- Section 12: uncertainty ----


def test_uncertain_item_uses_high_end_and_says_estimate():
    sure = run(carbs_meal(80))
    unsure = run(carbs_meal(80, uncertain=True))
    assert sure.verdict == "green"
    assert unsure.verdict == "yellow"  # 80 x 1.25 = 100 g, above 89 g
    assert unsure.judged_carbs_g == Decimal(100)
    assert unsure.carbs_range == (80, 100)
    assert unsure.is_estimate is True
    assert "estimate" in unsure.notes
    assert sure.carbs_range is None and "estimate" not in sure.notes


def test_one_uncertain_item_scales_the_whole_meal():
    items = [
        MealItem(food=food("a"), grams=Decimal(40)),
        MealItem(food=food("b"), grams=Decimal(40), uncertain=True),
    ]
    assert run(items).judged_carbs_g == Decimal(100)


def test_uncertainty_never_makes_a_verdict_kinder():
    for carbs in range(0, 140, 7):
        order = ["green", "yellow", "red"]
        sure = run(carbs_meal(carbs)).verdict
        unsure = run(carbs_meal(carbs, uncertain=True)).verdict
        assert order.index(unsure) >= order.index(sure), carbs


# ---- Section 12: sugar rule ----


def test_sugar_rule_counts_only_sweets_and_drinks():
    fruit_chaat = food("fruit_chaat", "snacks", kcal=70, carbs=15, sugar=12, fiber=2)
    sweet_lassi = food("lassi_sweet", "drinks", kcal=99, carbs=15, sugar=14, protein=3, fat=3)
    chaat = run([MealItem(food=fruit_chaat, grams=Decimal(150))])
    lassi = run([MealItem(food=sweet_lassi, grams=Decimal(250))])
    assert chaat.verdict == "green"  # 18 g sugar, but snacks are not checked
    assert lassi.verdict == "red"  # 35 g sugar: limit 19.75 g, more than 50% over
    assert lassi.reasons[0].code == "sugar_over"
    assert lassi.reasons[0].params == {"sugar": 35, "limit": 20}


def test_sugar_rule_yellow_between_limit_and_half_over():
    drink = food("drink", "drinks", carbs=10, sugar=10)
    assert run([MealItem(food=drink, grams=Decimal(250))]).verdict == "yellow"  # 25 g sugar
    assert run([MealItem(food=drink, grams=Decimal(190))]).verdict == "green"  # 19 g sugar


# ---- Section 12: insulin note ----


@pytest.mark.parametrize("carbs", [40, 100, 130])  # green, yellow, red
def test_insulin_note_on_every_verdict(carbs):
    result = run(carbs_meal(carbs), uses_insulin=True)
    assert "insulin" in result.notes
    assert "insulin" not in run(carbs_meal(carbs)).notes


def test_low_sugar_help_for_insulin_users_with_very_low_carb_meal():
    assert "hypo_help" in run(carbs_meal(10), uses_insulin=True).notes
    assert "hypo_help" not in run(carbs_meal(10)).notes
    assert "hypo_help" not in run(carbs_meal(40), uses_insulin=True).notes


def test_every_verdict_has_the_footer():
    for carbs in (40, 100, 130):
        assert run(carbs_meal(carbs)).notes[-1] == "footer"


# ---- Day limits (section 7) ----


def test_meal_taking_the_day_over_by_more_than_10_pct_is_red():
    day = DaySoFar(kcal=Decimal(1000), carbs_g=Decimal(260))
    result = run(carbs_meal(70), day=day)  # 330 g > 296 x 1.1 = 325.6
    assert result.verdict == "red"
    assert result.reasons[0].code == "day_carbs_over"
    assert result.reasons[0].params == {"day_total": 330, "over": 34}


def test_meal_using_all_remaining_carbs_is_yellow():
    day = DaySoFar(kcal=Decimal(1000), carbs_g=Decimal(240))
    result = run(carbs_meal(60), day=day)  # 56 g left, meal is 60 g, day 300 g < 325.6
    assert result.verdict == "yellow"
    assert result.reasons[0].code == "day_carbs_used_up"
    assert result.reasons[0].params == {"remaining": 56}


def test_day_calories_over_by_more_than_10_pct_is_red():
    day = DaySoFar(kcal=Decimal(2600), carbs_g=Decimal(0))
    kcal_only = food(carbs=0, kcal=100)
    result = run([MealItem(food=kcal_only, grams=Decimal(300))], day=day)  # 2900 > 2896.3
    assert result.verdict == "red"
    assert "day_kcal_over" in [r.code for r in result.reasons]


# ---- Fibre credit ----


def test_fibre_credit_raises_meal_carb_thresholds_by_10_pct():
    high_fibre = food("daal", "daal_legumes", carbs=100, fiber=10)
    no_credit = run(carbs_meal(95))  # 107% of 89 g
    credit = run([MealItem(food=high_fibre, grams=Decimal(95))])  # 9.5 g fibre
    assert no_credit.verdict == "yellow"
    assert credit.verdict == "green"  # threshold is now 110%
    assert credit.fibre_credit is True


# ---- Oil level ----


def test_oil_level_changes_fat_and_calories_of_adjustable_foods():
    curry = replace(food("curry", "meat_curries", kcal=185, carbs=4, protein=17, fat=11),
                    fat_adjustable=True)  # fmt: skip
    medium = meal_totals([MealItem(food=curry, grams=Decimal(200))], RULES)
    high = meal_totals([MealItem(food=curry, grams=Decimal(200), fat_level="high")], RULES)
    low = meal_totals([MealItem(food=curry, grams=Decimal(200), fat_level="low")], RULES)
    assert high.fat_g - medium.fat_g == 10  # +5 g per 100 g
    assert high.kcal - medium.kcal == 90
    assert medium.fat_g - low.fat_g == 8


def test_oil_level_ignored_for_other_foods():
    plain = meal_totals(carbs_meal(50), RULES)
    high = meal_totals(carbs_meal(50, fat_level="high"), RULES)
    assert plain.fat_g == high.fat_g


# ---- Reasons and swaps ----


def test_reason_numbers_match_section_7_example():
    result = run(carbs_meal(106))
    assert result.reasons[0].code == "carbs_over_meal"
    assert render_reasons(result.reasons, "lunch", "en", MESSAGES) == [
        "106 g carbs, 17 g over your lunch target"
    ]


def test_at_most_two_reasons_most_serious_first():
    sweet = food("mithai", "sweets", kcal=400, carbs=55, sugar=42, fat=18)
    result = run([MealItem(food=sweet, grams=Decimal(250))])
    assert result.verdict == "red"
    assert len(result.reasons) == 2
    assert all(r.level == "red" for r in result.reasons)


def test_green_meal_gets_one_positive_reason_and_no_swap():
    result = run(carbs_meal(45))
    assert [r.code for r in result.reasons] == ["within_target"]
    assert render_reasons(result.reasons, "lunch", "en", MESSAGES) == [
        "45 g carbs of your 89 g lunch target"
    ]
    assert result.swap_id is None


def test_reasons_render_in_urdu():
    result = run(carbs_meal(106))
    text = render_reasons(result.reasons, "lunch", "ur", MESSAGES)[0]
    assert "106" in text and "17" in text and "دوپہر" in text


def test_first_matching_swap_is_used():
    roti = food("roti_wheat", "breads")
    assert run([MealItem(food=roti, grams=Decimal(110))]).swap_id == "breads_one_less"
    rice = food("rice_plain", "rice_dishes")
    assert run([MealItem(food=rice, grams=Decimal(110))]).swap_id == "rice_halve"
    drink = food("chai", "drinks", carbs=10, sugar=10)
    assert run([MealItem(food=drink, grams=Decimal(400))]).swap_id == "drinks_no_sugar"
    other = food("lobia", "daal_legumes")
    assert run([MealItem(food=other, grams=Decimal(110))]).swap_id == "smaller_portion"


# ---- Config, not code (M3 "done when") ----


def test_changing_a_threshold_in_config_changes_the_verdict(tmp_path):
    from app.core.config import get_settings

    raw = yaml.safe_load((get_settings().config_dir / "rules.yaml").read_text(encoding="utf-8"))
    raw["verdict"]["meal_red_above_pct"] = 110
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    stricter = load_rules(path)
    assert run(carbs_meal(LUNCH.carbs_g * Decimal("1.2"))).verdict == "yellow"
    assert run(carbs_meal(LUNCH.carbs_g * Decimal("1.2")), rules=stricter).verdict == "red"
