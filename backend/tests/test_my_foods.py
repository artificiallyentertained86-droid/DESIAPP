"""M9: My foods (foods a user types in with their own values), the calorie period setting,
carbs, protein and fat per meal item, and the week ending this Sunday (DECISIONS D9.1 to D9.5)."""

import re
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.models.food import Food
from app.models.user import User
from app.vision.process import allowed_foods
from tests.conftest import bearer
from tests.test_me import put_profile
from tests.test_reports_pilot import admin  # noqa: F401  (fixture)
from tests.test_scans_api import unchanged, upload

KABAB = {
    "name": "Canteen kabab roll",
    "category": "snacks",
    "serving_name": "piece",
    "serving_count": 1,
    "grams": 60,
    "kcal": 150,
    "carbs_g": 6,
    "protein_g": 9,
    "fat_g": 10,
    "sugar_g": 1,
    "fiber_g": 1,
}


def add(api, **changes):
    return api.post("/v1/me/foods", json=KABAB | changes)


@pytest.fixture
def kabab(api):
    put_profile(api)
    response = add(api)
    assert response.status_code == 201, response.text
    return response.json()


def other_client(test_app, db_session, email="other@example.com"):
    other = User(email=email, consent_at=datetime.now(UTC))
    db_session.add(other)
    db_session.flush()
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(other.id))
    put_profile(client)
    return client


# ------------------------------------------------------------------ adding a food


def test_a_typed_food_keeps_the_values_for_its_serving(kabab):
    assert kabab["code"].startswith("my_") and kabab["is_mine"] is True
    assert kabab["name"] == "Canteen kabab roll" and kabab["verified"] is False
    assert kabab["portions"] == [
        {"unit": "piece", "label": "piece", "grams": 60.0, "is_default": True}
    ]
    per = kabab["per_100g"]
    assert per["kcal"] == 250 and per["protein_g"] == 15 and per["fat_g"] == pytest.approx(16.67)


def test_logging_it_gives_back_the_users_numbers(kabab, api):
    meal = api.post(
        "/v1/meals/manual",
        json={
            "meal_type": "snack",
            "items": [{"food_code": kabab["code"], "portion_unit": "piece", "portion_count": 2}],
        },
    ).json()
    item = meal["items"][0]
    assert (item["kcal"], item["carbs_g"], item["protein_g"], item["fat_g"]) == (300, 12, 18, 20)
    assert item["is_mine"] is True and item["fiber_g"] == 2
    assert meal["totals"]["protein_g"] == 18
    # The user's own values are not "estimated foods" of ours
    assert meal["has_estimated_foods"] is False


def test_every_meal_item_has_protein_fat_and_fibre(api):
    put_profile(api)
    meal = api.post(
        "/v1/meals/manual",
        json={
            "meal_type": "lunch",
            "items": [{"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 2}],
        },
    ).json()
    item = meal["items"][0]
    assert item["protein_g"] > 0 and item["fat_g"] > 0 and item["fiber_g"] > 0
    assert item["is_mine"] is False


def test_it_can_replace_a_scanned_food_on_confirm(kabab, api):
    scan = upload(api).json()
    items = unchanged(scan)
    items[1] = {"food_code": kabab["code"], "portion_unit": "piece", "portion_count": 1}
    meal = api.post(f"/v1/scans/{scan['id']}/confirm", json={"items": items, "save": False})
    assert meal.status_code == 200
    assert meal.json()["items"][1]["name"] == "Canteen kabab roll"


def test_search_and_the_food_cache_include_my_foods(kabab, api):
    found = api.get("/v1/foods/search", params={"q": "canteen"}).json()["results"]
    assert found[0]["code"] == kabab["code"]
    cached = api.get("/v1/foods").json()["foods"]
    assert kabab["code"] in {f["code"] for f in cached}
    assert api.get("/v1/me/foods").json()["foods"][0]["code"] == kabab["code"]


def test_values_that_cannot_be_right_are_refused(api):
    put_profile(api)
    assert add(api, kcal=400).json()["error"]["code"] == "values_do_not_add_up"
    assert add(api, grams=5).json()["error"]["code"] == "values_too_high_for_weight"
    assert add(api, sugar_g=8).status_code == 422  # sugar is part of carbs
    assert add(api, name="  !! ").status_code == 422
    # Small rounding on a packet label is fine
    assert add(api, kcal=162).status_code == 201


def test_thirty_new_foods_a_day_at_most(api):
    put_profile(api)
    codes = [add(api, name=f"Kabab {n}").status_code for n in range(31)]
    assert codes[:30] == [201] * 30 and codes[30] == 429


def test_removing_hides_it_but_old_meals_keep_it(kabab, api):
    api.post(
        "/v1/meals/manual",
        json={"meal_type": "snack", "items": [{"food_code": kabab["code"], "grams": 60}]},
    )
    assert api.delete(f"/v1/me/foods/{kabab['code']}").status_code == 204
    assert api.get("/v1/me/foods").json()["foods"] == []
    assert api.get("/v1/meals").json()["meals"][0]["items"][0]["name"] == "Canteen kabab roll"
    again = api.post(
        "/v1/meals/manual",
        json={"meal_type": "snack", "items": [{"food_code": kabab["code"], "grams": 60}]},
    )
    assert again.json()["error"]["code"] == "unknown_food"


# ------------------------------------------------------------------ privacy


def test_nobody_else_sees_or_logs_my_food(kabab, test_app, db_session):
    other = other_client(test_app, db_session)
    found = other.get("/v1/foods/search", params={"q": "canteen kabab roll"}).json()["results"]
    assert kabab["code"] not in {f["code"] for f in found}
    assert kabab["code"] not in {f["code"] for f in other.get("/v1/foods").json()["foods"]}
    logged = other.post(
        "/v1/meals/manual",
        json={"meal_type": "snack", "items": [{"food_code": kabab["code"], "grams": 60}]},
    )
    assert logged.json()["error"]["code"] == "unknown_food"
    assert other.delete(f"/v1/me/foods/{kabab['code']}").status_code == 404


def test_the_vision_model_and_importer_use_shared_foods_only(kabab, db_session):
    from app.foods.seed import import_foods, parse_foods

    assert kabab["code"] not in {f.code for f in allowed_foods(db_session)}
    import_foods(db_session, parse_foods())
    db_session.commit()
    assert db_session.scalar(select(Food.active).where(Food.code == kabab["code"])) is True


def test_export_has_my_foods_and_deletion_removes_them(kabab, api, db_session):
    api.post(
        "/v1/meals/manual",
        json={"meal_type": "snack", "items": [{"food_code": kabab["code"], "grams": 60}]},
    )
    assert [f["name"] for f in api.get("/v1/me/export").json()["my_foods"]] == [
        "Canteen kabab roll"
    ]
    assert api.delete("/v1/me").status_code == 204
    assert db_session.scalar(select(func.count()).where(Food.owner_id.is_not(None))) == 0


# ------------------------------------------------------------------ the dietitian


def test_shared_foods_reach_the_dietitian_without_the_email(api, user, admin):  # noqa: F811
    put_profile(api)
    add(api, share_with_dietitian=True)
    add(api, name="Aloo tikki at home")  # not shared
    page = admin.get("/admin/user-foods")
    assert page.status_code == 200
    assert "Canteen kabab roll" in page.text and "Aloo tikki" not in page.text
    assert user.email not in page.text
    # Users' foods never appear in the food table or its CSV
    assert "Canteen kabab roll" not in admin.get("/admin/foods", params={"q": "canteen"}).text
    assert "Canteen kabab roll" not in admin.get("/admin/foods.csv").text

    code = re.search(r'action="/admin/user-foods/([^"]+)"', page.text).group(1)
    assert admin.post(f"/admin/user-foods/{code}", data={"note": "x"}).status_code == 403
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)
    done = admin.post(f"/admin/user-foods/{code}", data={"csrf": csrf, "note": "Added as kabab"})
    assert done.status_code == 303
    assert "Canteen kabab roll" not in admin.get("/admin/user-foods").text
    assert "Added as kabab" in admin.get("/admin/user-foods", params={"status": "all"}).text


# ------------------------------------------------------------------ calorie period and week


def test_the_calorie_period_is_a_saved_setting(api):
    put_profile(api)
    assert api.get("/v1/me").json()["settings"]["calorie_period"] == "day"
    saved = api.put("/v1/me/settings", json={"calorie_period": "week"})
    assert saved.json()["settings"]["calorie_period"] == "week"
    assert api.put("/v1/me/settings", json={"calorie_period": "month"}).status_code == 422


def test_the_week_can_end_this_sunday(api, monkeypatch):
    import app.meals.service as meals

    monkeypatch.setattr(meals, "today", lambda: date(2026, 12, 23))  # a Wednesday
    put_profile(api)
    week = api.get("/v1/summary/week", params={"end_date": "2026-12-27"})
    assert week.status_code == 200
    days = week.json()["days"]
    assert days[0]["date"] == "2026-12-21" and days[-1]["date"] == "2026-12-27"
    too_far = date(2026, 12, 23) + timedelta(days=8)
    assert api.get("/v1/summary/week", params={"end_date": str(too_far)}).status_code == 422
