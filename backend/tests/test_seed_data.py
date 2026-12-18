"""Quality checks on data/foods_seed.csv itself (no database needed)."""

from collections import Counter
from decimal import Decimal

import pytest

from app.core.constants import FOOD_CATEGORIES
from app.foods.seed import load_units, parse_foods


@pytest.fixture(scope="module")
def foods():
    return parse_foods(units=load_units())


@pytest.fixture(scope="module")
def by_code(foods):
    return {f.code: f for f in foods}


def test_seed_has_about_200_foods(foods):
    assert len(foods) >= 200


def test_every_category_has_foods_and_one_fallback(foods):
    counts = Counter(f.category for f in foods)
    fallbacks = Counter(f.category for f in foods if f.is_fallback)
    for category in FOOD_CATEGORIES:
        assert counts[category] >= 5, category
        assert fallbacks[category] == 1, category


def test_every_food_has_three_names_and_one_default_portion(foods):
    for food in foods:
        assert food.name_en and food.name_ur and food.name_roman, food.code
        assert sum(p.is_default for p in food.portions) == 1, food.code


def test_draft_data_is_marked_unverified(foods):
    """Option A: every row is an estimate until a dietitian reviews it."""
    assert not any(f.verified for f in foods)
    assert all("not verified" in f.data_source for f in foods)


def test_energy_matches_macros(foods):
    for food in foods:
        n = food.nutrients
        expected = (
            4 * n["carbs_100g"] + 4 * n["protein_100g"] + 9 * n["fat_100g"] + 2 * n["fiber_100g"]
        )
        assert abs(n["kcal_100g"] - expected) <= max(Decimal(25), expected * Decimal("0.15")), (
            food.code
        )


def test_section_5_examples_are_present(by_code):
    """The seed covers each example named in section 5 of the spec."""
    for code in [
        "roti_wheat", "roti_white", "naan_plain", "paratha_plain", "puri", "sheermal",
        "bread_white", "rice_plain", "biryani_chicken", "pulao_chicken", "khichdi", "zarda",
        "daal_chana", "daal_mash", "daal_masoor", "chana_masala", "lobia", "rajma",
        "chicken_karahi", "nihari", "haleem", "aloo_gosht", "keema", "seekh_kebab",
        "chapli_kebab", "aloo_gobi", "bhindi", "palak", "karela", "baingan_bharta",
        "mixed_sabzi", "raita", "samosa_aloo", "pakora", "papri_chaat", "dahi_bhalla",
        "fruit_chaat", "paratha_roll", "halwa_suji", "kheer", "gulab_jamun", "jalebi",
        "barfi", "halwa_gajar", "chai_sugar", "chai_no_sugar", "lassi_sweet",
        "lassi_salted", "sugarcane_juice", "rooh_afza", "halwa_puri_plate", "omelette",
        "bread_butter", "apple", "banana", "mango", "orange", "dates", "guava", "melon",
    ]:  # fmt: skip
        assert code in by_code, code


def test_home_and_restaurant_versions_differ_in_fat(by_code):
    for home, restaurant in [
        ("biryani_chicken", "biryani_chicken_restaurant"),
        ("chicken_karahi", "chicken_karahi_restaurant"),
        ("nihari", "nihari_restaurant"),
    ]:
        assert by_code[restaurant].nutrients["fat_100g"] > by_code[home].nutrients["fat_100g"]


def test_sugary_foods_sit_where_the_sugar_rule_checks_them(foods):
    """Section 7 checks sugar only for sweets and drinks (DECISIONS D1.8)."""
    for food in foods:
        if food.nutrients["sugar_100g"] >= 20 and food.category != "fruit":
            assert food.category in {"sweets", "drinks", "extras"}, food.code


def test_chai_alias_points_to_chai_with_sugar(by_code):
    """Ambiguous words go to the stricter food: plain 'chai' means chai with sugar."""
    aliases = {text for text, _ in by_code["chai_sugar"].aliases}
    assert "chai" in aliases
    assert "chai" not in {text for text, _ in by_code["chai_no_sugar"].aliases}
