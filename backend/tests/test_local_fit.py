"""M6 backend: Ramadan mode, settings, iftar swaps, the cached food list and queued scans."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import update

from app.calendar import hijri
from app.models.food import Food
from tests.test_me import put_profile
from tests.test_scans_api import jpeg


def test_umm_al_qura_ramadan_dates():
    assert hijri(date(2026, 2, 18)).is_ramadan  # 1 Ramadan 1447
    assert not hijri(date(2026, 3, 20)).is_ramadan  # 1 Shawwal 1447
    assert hijri(date(2027, 2, 8)).year == 1448 and hijri(date(2027, 2, 8)).is_ramadan


@pytest.fixture
def ramadan_day(monkeypatch):
    """Make today 10 February 2027 (Ramadan 1448)."""
    import app.targets.service as service

    monkeypatch.setattr(service, "meals_today", lambda: date(2027, 2, 10))


def test_settings_in_me_outside_ramadan(api, monkeypatch):
    import app.targets.service as service

    monkeypatch.setattr(service, "meals_today", lambda: date(2026, 12, 18))
    settings = api.get("/v1/me").json()["settings"]
    assert settings == {
        "ramadan_mode": False,
        "is_ramadan": False,
        "ramadan_prompt_due": False,
        "hijri_date": "1448-07-09",
        "calorie_period": "day",
    }


def test_ramadan_offer_is_made_once_a_year(api, ramadan_day):
    assert api.get("/v1/me").json()["settings"]["ramadan_prompt_due"] is True
    after = api.put("/v1/me/settings", json={"dismiss_ramadan_prompt": True}).json()
    assert after["settings"]["ramadan_prompt_due"] is False
    assert after["settings"]["ramadan_mode"] is False


def test_turning_ramadan_mode_on_and_off(api, ramadan_day):
    on = api.put("/v1/me/settings", json={"ramadan_mode": True}).json()["settings"]
    assert on["ramadan_mode"] is True and on["ramadan_prompt_due"] is False
    off = api.put("/v1/me/settings", json={"ramadan_mode": False}).json()["settings"]
    assert off["ramadan_mode"] is False and off["ramadan_prompt_due"] is False  # already asked


def test_settings_change_language(api):
    me = api.put("/v1/me/settings", json={"language": "ur_roman"}).json()
    assert me["user"]["language"] == "ur_roman"
    assert api.put("/v1/me/settings", json={"language": "fr"}).status_code == 422


def log(api, meal_type, *items):
    response = api.post("/v1/meals/manual", json={"meal_type": meal_type, "items": list(items),
                                                  "save": False})  # fmt: skip
    assert response.status_code == 200, response.text
    return response.json()["verdict"]


def test_ramadan_meals_carry_the_fasting_note(api):
    put_profile(api)
    roti = {"food_code": "roti_wheat", "portion_unit": "roti"}
    for meal_type in ("suhoor", "iftar", "night_snack"):
        verdict = log(api, meal_type, roti)
        assert "ramadan" in verdict["note_codes"]
        assert verdict["notes"][verdict["note_codes"].index("ramadan")].startswith(
            "If you take insulin or diabetes tablets and plan to fast"
        )
    assert "ramadan" not in log(api, "lunch", roti)["note_codes"]


@pytest.mark.parametrize(
    ("item", "swap"),
    [
        ({"food_code": "dates", "grams": 240}, "iftar_dates"),  # 168 g carbs
        ({"food_code": "rooh_afza", "portion_unit": "glass", "portion_count": 2}, "iftar_drinks"),
        ({"food_code": "samosa_aloo", "portion_unit": "piece", "portion_count": 8}, "iftar_fried"),
    ],
)
def test_iftar_swaps(api, item, swap):
    put_profile(api)
    verdict = log(api, "iftar", item)
    assert verdict["code"] in {"yellow", "red"}
    assert verdict["swap_id"] == swap
    # The same food outside iftar gets an ordinary swap.
    assert log(api, "dinner", item)["swap_id"] != swap


def test_food_list_for_the_offline_cache(api):
    response = api.get("/v1/foods", params={"lang": "ur"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["foods"]) >= 200
    rice = next(f for f in body["foods"] if f["code"] == "rice_plain")
    assert rice["name"] == "سادہ چاول"
    assert {"chawal", "rice", "چاول"} <= set(rice["search_names"])
    assert response.headers["ETag"] == f'"{body["version"]}"'
    assert response.headers.get("content-encoding") == "gzip"  # small on slow networks


def test_unchanged_food_list_answers_304(api, db_session):
    first = api.get("/v1/foods")
    etag = first.headers["ETag"]
    again = api.get("/v1/foods", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.content == b""

    db_session.execute(
        update(Food).where(Food.code == "roti_wheat").values(updated_at=datetime.now(UTC))
    )
    db_session.flush()
    changed = api.get("/v1/foods", headers={"If-None-Match": etag})
    assert changed.status_code == 200 and changed.headers["ETag"] != etag


def test_food_list_needs_sign_in(anon):
    assert anon.get("/v1/foods").status_code == 401


def scan(api, **data):
    return api.post(
        "/v1/scans",
        files={"image": ("m.jpg", jpeg(), "image/jpeg")},
        data={"meal_type": "lunch", **data},
    )


def test_queued_photo_counts_for_the_day_it_was_taken(api):
    put_profile(api)
    taken = datetime.now(UTC) - timedelta(days=2)
    body = scan(api, taken_at=taken.isoformat()).json()
    items = [{"food_code": i["food"]["code"], "grams": i["grams"], "scan_item_id": i["id"]}
             for i in body["items"]]  # fmt: skip
    meal = api.post(f"/v1/scans/{body['id']}/confirm", json={"items": items}).json()
    from zoneinfo import ZoneInfo

    assert meal["logged_on"] == str(taken.astimezone(ZoneInfo("Asia/Karachi")).date())


@pytest.mark.parametrize(
    "taken_at",
    [
        (datetime.now(UTC) - timedelta(days=8)).isoformat(),
        (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        datetime.now().replace(tzinfo=None).isoformat(),
    ],
)
def test_bad_taken_at(api, taken_at):
    put_profile(api)
    response = scan(api, taken_at=taken_at)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
