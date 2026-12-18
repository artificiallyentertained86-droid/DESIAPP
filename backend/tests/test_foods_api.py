"""GET /v1/foods/search (spec section 8; M1 'done when': chawal, چاول and rice find rice)."""

import pytest
from sqlalchemy import update

from app.models.food import Food


def _codes(api, q, **params):
    response = api.get("/v1/foods/search", params={"q": q, **params})
    assert response.status_code == 200, response.text
    return [food["code"] for food in response.json()["results"]]


@pytest.mark.parametrize("q", ["chawal", "چاول", "rice", "Chawal", "plain rice", "ابلے چاول"])
def test_rice_in_three_languages(api, q):
    assert _codes(api, q)[0] == "rice_plain"


@pytest.mark.parametrize(
    ("q", "expected_first"),
    [
        ("roti", "roti_wheat"),
        ("روٹی", "roti_wheat"),
        ("chai", "chai_sugar"),
        ("چائے", "chai_sugar"),
        ("چاۓ", "chai_sugar"),
        ("pheeki chai", "chai_no_sugar"),
        ("daal", "daal_mixed"),
        ("dal", "daal_mixed"),
        ("channay", "chana_masala"),
        ("biryani", "biryani_chicken"),
        ("biryni", "biryani_chicken"),  # typo
        ("karahi chicken", "chicken_karahi"),  # words swapped
        ("salan", "chicken_curry"),
        ("rayta", "raita"),
        ("samosa", "samosa_aloo"),
        ("anda", "egg_boiled"),
        ("كباب", "seekh_kebab"),  # Arabic-keyboard kaf
    ],
)
def test_common_searches(api, q, expected_first):
    assert _codes(api, q)[0] == expected_first


def test_result_shape_and_urdu_labels(api):
    response = api.get("/v1/foods/search", params={"q": "roti", "lang": "ur", "limit": 1})
    food = response.json()["results"][0]
    assert response.json()["lang"] == "ur"
    assert food["name"] == "چپاتی"
    assert food["name_en"] == "Chapati (whole wheat roti)"
    assert food["verified"] is False
    assert food["per_100g"]["carbs_g"] == 46.0
    assert food["portions"] == [
        {"unit": "roti", "label": "روٹی", "grams": 40.0, "is_default": True}
    ]


def test_roman_urdu_labels(api):
    food = api.get("/v1/foods/search", params={"q": "chawal", "lang": "ur_roman"}).json()
    rice = food["results"][0]
    assert rice["name"] == "sada chawal"
    default = [p for p in rice["portions"] if p["is_default"]]
    assert default == [
        {"unit": "plate_medium", "label": "darmiyani plate", "grams": 250.0, "is_default": True}
    ]


def test_fallback_ranks_below_real_foods(api):
    codes = _codes(api, "curry", limit=50)
    assert "generic_curry" in codes
    assert codes.index("generic_curry") > codes.index("chicken_curry")


def test_inactive_food_is_not_returned(api, db_session):
    db_session.execute(update(Food).where(Food.code == "jalebi").values(active=False))
    db_session.flush()
    assert "jalebi" not in _codes(api, "jalebi")


def test_limit_and_no_results(api):
    assert len(_codes(api, "a", limit=3)) == 3
    assert _codes(api, "xyzzyq") == []


@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({"q": "!!!"}, "validation_error"),
        ({"q": ""}, "validation_error"),
        ({"q": "x" * 61}, "validation_error"),
        ({"q": "roti", "lang": "fr"}, "validation_error"),
        ({"q": "roti", "limit": 0}, "validation_error"),
        ({}, "validation_error"),
    ],
)
def test_bad_requests_use_error_shape(api, params, code):
    response = api.get("/v1/foods/search", params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
