"""Manual meal logging, the diary and summaries, with real foods from the seed table.

Reference user (section 12): lunch budget 790 kcal and 89 g carbs; 2633 kcal and 296 g a day.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.meals.service import today
from app.models.food import Food
from app.models.meal import DailySummary, MealLog
from app.rules.config import get_rules
from tests.test_me import put_profile

TODAY = today()


def log(api, items, meal_type="lunch", **extra):
    response = api.post("/v1/meals/manual", json={"meal_type": meal_type, "items": items, **extra})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def ready(api):
    """The reference user with a profile."""
    put_profile(api)
    return api


ROTI_KARAHI = [
    {"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 2},
    {"food_code": "chicken_karahi", "portion_unit": "katori"},
]


def test_everyday_lunch_is_green_with_numbers(ready):
    meal = log(ready, ROTI_KARAHI)
    assert meal["saved"] is True and meal["id"]
    assert [i["grams"] for i in meal["items"]] == [80.0, 180.0]
    assert meal["totals"]["carbs_g"] == 44.0  # 2 x 40 g x 46% + 180 g x 4%
    assert meal["totals"]["kcal"] == 546
    v = meal["verdict"]
    assert v["code"] == "green"
    assert v["label"] == "Good choice"
    assert v["reasons"] == ["44 g carbs of your 89 g lunch target"]
    assert v["swap"] is None
    assert v["notes"] == ["Estimate only. Talk to your doctor or dietitian."]
    assert meal["budget"] == {
        "meal_type": "lunch",
        "kcal": 790,
        "carbs_g": 89,
        "sugar_limit_g": 19.8,
    }
    assert meal["day"]["carbs_left"] == 252
    assert meal["has_estimated_foods"] is True  # the draft food table is unverified
    assert meal["rules_version"] == get_rules().version


def test_large_biryani_is_yellow_with_rice_swap(ready):
    meal = log(ready, [{"food_code": "biryani_chicken", "portion_unit": "plate_large"}])
    v = meal["verdict"]
    assert v["code"] == "yellow"
    assert v["reasons"][0] == "99 g carbs, 10 g over your lunch target"
    assert v["swap_id"] == "rice_halve"
    assert v["swap"] == "Halve the rice and add daal or a vegetable curry."


def test_section_12_sugar_rule_fruit_chaat_vs_sweet_lassi(ready):
    chaat = log(ready, [{"food_code": "fruit_chaat", "portion_unit": "katori"}], save=False)
    lassi = log(ready, [{"food_code": "lassi_sweet", "portion_unit": "glass"}], save=False)
    assert chaat["verdict"]["code"] == "green"  # 18 g sugar, snacks are not checked
    assert lassi["verdict"]["code"] == "red"  # 35 g sugar against a 19.75 g limit
    assert lassi["verdict"]["reason_codes"][0] == {
        "code": "sugar_over",
        "params": {"sugar": 35, "limit": 20},
    }
    assert lassi["verdict"]["swap"] == "Switch to chai or lassi without sugar."


def test_section_12_insulin_note(ready, api):
    put_profile(api, uses_insulin=True)
    meal = log(ready, ROTI_KARAHI)
    assert "Follow your doctor's plan for meals and insulin." in meal["verdict"]["notes"]


def test_low_sugar_help_card_for_insulin_user_with_low_carb_meal(api):
    put_profile(api, uses_insulin=True)
    meal = log(api, [{"food_code": "egg_boiled", "portion_unit": "egg", "portion_count": 2}])
    assert "hypo_help" in meal["verdict"]["note_codes"]
    assert meal["verdict"]["notes"][-2].startswith("Shaky, sweating or confused?")


def test_oil_level_changes_fat(ready):
    medium = log(ready, [{"food_code": "chicken_karahi", "grams": 200}], save=False)
    high = log(
        ready, [{"food_code": "chicken_karahi", "grams": 200, "fat_level": "high"}], save=False
    )
    assert high["totals"]["fat_g"] - medium["totals"]["fat_g"] == pytest.approx(10.0)
    assert high["items"][0]["fat_level"] == "high"
    roti = log(ready, [{"food_code": "roti_wheat", "grams": 80, "fat_level": "high"}], save=False)
    assert roti["items"][0]["fat_level"] is None  # roti has no oil level


def test_preview_is_not_saved(ready):
    meal = log(ready, ROTI_KARAHI, save=False)
    assert meal["id"] is None and meal["saved"] is False
    assert ready.get("/v1/meals").json()["meals"] == []


def test_second_meal_counts_the_first_in_the_day(ready):
    log(ready, ROTI_KARAHI, meal_type="breakfast")
    second = log(ready, ROTI_KARAHI, meal_type="dinner")
    assert second["day"]["carbs_g"] == 88
    assert second["day"]["carbs_left"] == 296 - 88


def test_day_used_up_turns_yellow(ready):
    big = [{"food_code": "rice_plain", "grams": 900}]  # 252 g carbs
    log(ready, big, meal_type="breakfast")
    meal = log(ready, [{"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 2}])
    # 37 g carbs with 44 g left: fine. One more roti (18 g, 7 g left) uses up the day.
    assert meal["verdict"]["code"] == "green"
    third = log(ready, [{"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 1}],
                meal_type="snack")  # fmt: skip
    assert third["verdict"]["code"] == "yellow"
    assert third["verdict"]["reason_codes"][0]["code"] == "day_carbs_used_up"


def test_reasons_and_names_follow_the_user_language(ready, api):
    put_profile(api, language="ur")
    meal = log(ready, ROTI_KARAHI)
    assert meal["verdict"]["label"] == "اچھا انتخاب"
    assert meal["items"][0]["name"] == "چپاتی"
    assert "89" in meal["verdict"]["reasons"][0] and "دوپہر" in meal["verdict"]["reasons"][0]

    put_profile(api, language="en")  # stored meals are re-worded in the new language
    assert ready.get("/v1/meals").json()["meals"][0]["verdict"]["label"] == "Good choice"


def test_blocked_user_logs_meals_without_a_verdict(api):
    put_profile(api, sex="female", is_pregnant=True)
    meal = log(api, ROTI_KARAHI)
    assert meal["verdict"]["code"] == "none"
    assert meal["verdict"]["reasons"] == [] and meal["verdict"]["swap"] is None
    assert meal["verdict"]["note_codes"] == ["not_eligible", "footer"]
    assert meal["budget"] is None and meal["day"]["kcal_target"] is None
    assert len(api.get("/v1/meals").json()["meals"]) == 1


def test_logging_needs_a_profile(api):
    response = api.post("/v1/meals/manual", json={"meal_type": "lunch", "items": ROTI_KARAHI})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "profile_required"


@pytest.mark.parametrize(
    ("item", "code"),
    [
        ({"food_code": "pizza_margherita", "grams": 100}, "unknown_food"),
        ({"food_code": "rice_plain", "portion_unit": "roti"}, "unit_not_available"),
        ({"food_code": "rice_plain", "grams": 100, "portion_unit": "katori"}, "validation_error"),
        ({"food_code": "rice_plain"}, "validation_error"),
        ({"food_code": "rice_plain", "grams": 0}, "validation_error"),
        ({"food_code": "rice_plain", "portion_unit": "plate_large", "portion_count": 10},
         "validation_error"),  # 3500 g
        ({"food_code": "rice_plain", "grams": 100, "fat_level": "extra"}, "validation_error"),
    ],
)  # fmt: skip
def test_bad_items(ready, item, code):
    response = ready.post("/v1/meals/manual", json={"meal_type": "lunch", "items": [item]})
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == code


def test_inactive_food_cannot_be_logged(ready, db_session):
    db_session.execute(update(Food).where(Food.code == "jalebi").values(active=False))
    response = ready.post(
        "/v1/meals/manual",
        json={"meal_type": "snack", "items": [{"food_code": "jalebi", "grams": 50}]},
    )
    assert response.json()["error"]["code"] == "unknown_food"


def test_future_date_is_rejected(ready):
    response = ready.post(
        "/v1/meals/manual",
        json={"meal_type": "lunch", "items": ROTI_KARAHI,
              "logged_on": str(TODAY + timedelta(days=3))},
    )  # fmt: skip
    assert response.status_code == 422


def test_diary_keeps_values_when_the_food_table_changes(ready, db_session):
    log(ready, [{"food_code": "roti_wheat", "grams": 100}])
    db_session.execute(update(Food).where(Food.code == "roti_wheat").values(carbs_100g=10))
    db_session.flush()
    meal = ready.get("/v1/meals").json()["meals"][0]
    assert meal["items"][0]["carbs_g"] == 46.0


def test_summary_day_counts_and_targets(ready):
    log(ready, ROTI_KARAHI, meal_type="breakfast")
    log(ready, [{"food_code": "biryani_chicken", "portion_unit": "plate_large"}])
    day = ready.get("/v1/summary/day").json()
    assert day["date"] == str(TODAY)
    assert day["meals_count"] == 2
    assert (day["green_count"], day["yellow_count"], day["red_count"]) == (1, 1, 0)
    assert day["carbs_g"] == 143
    assert day["carbs_left"] == 296 - 143
    assert day["kcal_target"] == 2633
    assert [m["meal_type"] for m in day["meals"]] == ["lunch", "breakfast"]


def test_delete_meal_recounts_the_day(ready, db_session):
    first = log(ready, ROTI_KARAHI, meal_type="breakfast")
    log(ready, ROTI_KARAHI)
    assert ready.delete(f"/v1/meals/{first['id']}").status_code == 204
    day = ready.get("/v1/summary/day").json()
    assert day["meals_count"] == 1
    assert ready.delete(f"/v1/meals/{first['id']}").status_code == 404

    only = ready.get("/v1/meals").json()["meals"][0]
    ready.delete(f"/v1/meals/{only['id']}")
    assert db_session.scalar(select(DailySummary).where(DailySummary.date == TODAY)) is None


def test_users_cannot_see_or_delete_each_others_meals(ready, test_app, db_session):
    from fastapi.testclient import TestClient

    from app.models.user import User
    from tests.conftest import bearer

    meal = log(ready, ROTI_KARAHI)
    other = User(email="someone@example.com")
    db_session.add(other)
    db_session.flush()
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(other.id))
    assert client.get("/v1/meals").json()["meals"] == []
    assert client.delete(f"/v1/meals/{meal['id']}").status_code == 404
    assert db_session.get(MealLog, __import__("uuid").UUID(meal["id"])) is not None


def test_week_summary_has_seven_days(ready):
    yesterday = TODAY - timedelta(days=1)
    log(ready, ROTI_KARAHI, logged_on=str(yesterday))
    log(ready, [{"food_code": "lassi_sweet", "portion_unit": "glass"}], meal_type="snack")
    week = ready.get("/v1/summary/week").json()
    assert week["end_date"] == str(TODAY)
    assert [d["date"] for d in week["days"]][-2:] == [str(yesterday), str(TODAY)]
    assert len(week["days"]) == 7
    assert week["days"][-2]["green_count"] == 1
    assert week["days"][-1]["red_count"] == 1
    assert week["days"][0]["meals_count"] == 0


def test_meal_list_range(ready):
    log(ready, ROTI_KARAHI, logged_on=str(TODAY - timedelta(days=10)))
    assert ready.get("/v1/meals").json()["meals"] == []  # default: last 7 days
    older = ready.get("/v1/meals", params={"from": str(TODAY - timedelta(days=30))}).json()
    assert len(older["meals"]) == 1
    bad = ready.get("/v1/meals", params={"from": str(TODAY), "to": str(TODAY - timedelta(days=1))})
    assert bad.status_code == 422


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/v1/meals"), ("post", "/v1/meals/manual"), ("get", "/v1/summary/day"),
     ("get", "/v1/summary/week")],
)  # fmt: skip
def test_meal_routes_need_sign_in(anon, method, path):
    assert getattr(anon, method)(path).status_code == 401
