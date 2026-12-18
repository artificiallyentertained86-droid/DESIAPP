"""The dietitian's admin page (spec section 13, M7; DECISIONS D7.11 to D7.13).

M7 'done when': a food edited in the admin page appears in the app.
"""

import csv
import io
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.admin.auth import COOKIE, hash_password
from app.core.config import get_settings
from app.foods.seed import food_row, import_foods, load_units, parse_foods, parse_row
from app.models.auth import AuditEvent
from app.models.food import Food
from tests.conftest import bearer

PASSWORD = "a long kitchen-scale password"
ENTRY = f"dietitian:{hash_password(PASSWORD)}"


@pytest.fixture
def admin_on(monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_users", ENTRY)


@pytest.fixture
def browser(test_app, admin_on) -> TestClient:
    return TestClient(test_app, raise_server_exceptions=False, follow_redirects=False)


@pytest.fixture
def signed_in(browser) -> TestClient:
    response = browser.post("/admin/login", data={"name": "dietitian", "password": PASSWORD})
    assert response.status_code == 303, response.text
    return browser


def csrf_of(client: TestClient, path: str = "/admin/foods/new") -> str:
    page = client.get(path)
    assert page.status_code == 200, page.text
    return re.search(r'name="csrf" value="([^"]+)"', page.text).group(1)


def form_for(food: Food, **changes) -> dict[str, str]:
    row = food_row(food)
    data = {**row, "active": "yes" if food.active else "", **changes}
    for flag in ("verified", "fat_adjustable", "is_fallback", "active"):
        if data.get(flag) != "yes":
            data.pop(flag, None)  # unticked boxes are not sent
    for column in ("aliases_en", "aliases_roman", "aliases_ur"):
        data[column] = data[column].replace("|", "\n")
    return data


def food(db_session, code: str) -> Food:
    found = db_session.scalar(select(Food).where(Food.code == code))
    db_session.refresh(found)
    return found


def audit(db_session, event: str) -> list[AuditEvent]:
    return list(db_session.scalars(select(AuditEvent).where(AuditEvent.event == event)))


# ------------------------------------------------------------------ access


def test_without_admin_users_the_page_does_not_exist(test_app):
    client = TestClient(test_app, raise_server_exceptions=False)
    assert client.get("/admin/login").status_code == 404
    assert client.post("/admin/login", data={"name": "x", "password": "y"}).status_code == 404


def test_pages_need_a_session(browser, db_session):
    for path in ("/admin/foods", "/admin/foods/rice_plain", "/admin/foods/new", "/admin/foods.csv"):
        response = browser.get(path)
        assert response.status_code == 303 and response.headers["location"] == "/admin/login"
    before = food(db_session, "rice_plain").carbs_100g
    response = browser.post("/admin/foods/rice_plain", data={"carbs_100g": "1"})
    assert response.status_code == 303
    assert food(db_session, "rice_plain").carbs_100g == before


def test_sign_in_sets_a_locked_down_cookie(browser, db_session):
    response = browser.post("/admin/login", data={"name": "dietitian", "password": PASSWORD})
    assert response.status_code == 303 and response.headers["location"] == "/admin/foods"
    cookie = response.headers["set-cookie"]
    for part in ("HttpOnly", "SameSite=strict", "Path=/admin"):
        assert part.lower() in cookie.lower()
    assert [e.detail["admin"] for e in audit(db_session, "admin_sign_in")] == ["dietitian"]


def test_wrong_password_and_unknown_name_look_the_same(browser, db_session):
    wrong = browser.post("/admin/login", data={"name": "dietitian", "password": "nope nope nope"})
    unknown = browser.post("/admin/login", data={"name": "nobody", "password": PASSWORD})
    assert wrong.status_code == unknown.status_code == 401
    assert "Wrong name or password." in wrong.text and "Wrong name or password." in unknown.text
    assert COOKIE not in wrong.headers.get("set-cookie", "")
    assert len(audit(db_session, "admin_sign_in_failed")) == 2


def test_five_wrong_passwords_lock_the_name(browser):
    for _ in range(5):
        browser.post("/admin/login", data={"name": "dietitian", "password": "wrong password!"})
    locked = browser.post("/admin/login", data={"name": "dietitian", "password": PASSWORD})
    assert locked.status_code == 429
    assert "locked" in locked.text


def test_too_many_sign_ins_from_one_address(browser, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_sign_ins_per_15_min", 3)
    codes = [
        browser.post("/admin/login", data={"name": f"n{i}", "password": "x"}).status_code
        for i in range(4)
    ]
    assert codes == [401, 401, 401, 429]


def test_app_tokens_and_admin_sessions_cannot_be_swapped(signed_in, test_app, user):
    session_cookie = signed_in.cookies.get(COOKIE)
    # An app access token placed in the admin cookie is not a session.
    stranger = TestClient(test_app, raise_server_exceptions=False, follow_redirects=False)
    token = bearer(user.id)["Authorization"].removeprefix("Bearer ")
    stranger.cookies.set(COOKIE, token, path="/admin")
    assert stranger.get("/admin/foods").status_code == 303
    # And the admin session is not an app token.
    response = stranger.get("/v1/me", headers={"Authorization": f"Bearer {session_cookie}"})
    assert response.status_code == 401


def test_removing_an_admin_ends_their_session(signed_in, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_users", f"someone:{hash_password('x' * 12)}")
    assert signed_in.get("/admin/foods").status_code == 303


def test_admin_pages_have_strict_headers(signed_in):
    response = signed_in.get("/admin/foods")
    assert response.status_code == 200
    csp = response.headers["content-security-policy"]
    assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
    assert "script" not in response.text.lower()  # no JavaScript at all
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"


# ------------------------------------------------------------------ editing


def test_a_food_edited_in_the_admin_page_appears_in_the_app(signed_in, api, db_session):
    """M7 'done when'."""
    etag = api.get("/v1/foods", params={"lang": "en"}).headers["etag"]
    rice = food(db_session, "rice_plain")
    data = form_for(rice, carbs_100g="26", verified="yes", aliases_roman="sada chawal\nbhaat")
    data["csrf"] = csrf_of(signed_in, "/admin/foods/rice_plain")

    response = signed_in.post("/admin/foods/rice_plain", data=data)
    assert response.status_code == 303, response.text

    found = api.get("/v1/foods/search", params={"q": "bhaat"}).json()["results"]
    assert found[0]["code"] == "rice_plain"
    assert found[0]["per_100g"]["carbs_g"] == 26
    assert found[0]["verified"] is True
    # The phone's food cache sees a new version and downloads the change.
    fresh = api.get("/v1/foods", params={"lang": "en"}, headers={"If-None-Match": etag})
    assert fresh.status_code == 200 and fresh.headers["etag"] != etag

    rice = food(db_session, "rice_plain")
    assert rice.verified_by == "dietitian" and rice.verified_at is not None
    assert rice.edited_in_admin is True
    (event,) = audit(db_session, "food_edited")
    assert event.detail["admin"] == "dietitian" and event.detail["food"] == "rice_plain"
    assert event.detail["changes"]["carbs_100g"] == ["28", "26"]
    assert event.detail["changes"]["verified"] == ["no", "yes"]
    # The change history shows on the food's page.
    assert "carbs_100g: 28 → 26" in signed_in.get("/admin/foods/rice_plain").text


def test_bad_values_are_refused_and_nothing_changes(signed_in, db_session):
    rice = food(db_session, "rice_plain")
    data = form_for(rice, sugar_100g="40", gi="500")
    data["csrf"] = csrf_of(signed_in, "/admin/foods/rice_plain")
    response = signed_in.post("/admin/foods/rice_plain", data=data)
    assert response.status_code == 400
    assert "sugar_100g 40 is more than carbs_100g" in response.text
    assert "gi must be between 1 and 110" in response.text
    assert food(db_session, "rice_plain").sugar_100g == rice.sugar_100g
    assert audit(db_session, "food_edited") == []


def test_calories_must_match_the_macros(signed_in, db_session):
    data = form_for(food(db_session, "rice_plain"), kcal_100g="400")
    data["csrf"] = csrf_of(signed_in, "/admin/foods/rice_plain")
    response = signed_in.post("/admin/foods/rice_plain", data=data)
    assert response.status_code == 400 and "does not match the macros" in response.text


def test_a_name_cannot_belong_to_two_foods(signed_in, db_session):
    data = form_for(food(db_session, "rice_plain"), aliases_en="roti")
    data["csrf"] = csrf_of(signed_in, "/admin/foods/rice_plain")
    response = signed_in.post("/admin/foods/rice_plain", data=data)
    assert response.status_code == 400 and "already used by roti_wheat" in response.text


def test_a_category_keeps_its_fallback(signed_in, db_session):
    fallback = db_session.scalar(
        select(Food).where(Food.is_fallback.is_(True), Food.category == "breads")
    )
    data = form_for(fallback, is_fallback="")
    data["csrf"] = csrf_of(signed_in, f"/admin/foods/{fallback.code}")
    response = signed_in.post(f"/admin/foods/{fallback.code}", data=data)
    assert response.status_code == 400 and "make another food the fallback first" in response.text


def test_forms_without_the_csrf_token_are_refused(signed_in, db_session):
    rice = food(db_session, "rice_plain")
    for token in (None, "forged"):
        data = form_for(rice, carbs_100g="26")
        if token:
            data["csrf"] = token
        assert signed_in.post("/admin/foods/rice_plain", data=data).status_code == 403
    assert food(db_session, "rice_plain").carbs_100g == rice.carbs_100g


def test_add_a_food(signed_in, api, db_session):
    data = {
        "code": "khausa",
        "name_en": "Khow suey (noodles in coconut curry)",
        "name_roman": "khausa",
        "name_ur": "کھاؤسے",
        "aliases_en": "khow suey\nkhao suey",
        "aliases_roman": "",
        "aliases_ur": "",
        "category": "meat_curries",
        "kcal_100g": "160",
        "carbs_100g": "12",
        "sugar_100g": "1",
        "fiber_100g": "3",
        "protein_100g": "11",
        "fat_100g": "7.5",
        "sodium_mg_100g": "400",
        "gi": "",
        "portions": "katori:200*|plate_medium:300",
        "data_source": "Dietitian entry",
        "notes": "",
        "active": "yes",
        "fat_adjustable": "yes",
        "csrf": csrf_of(signed_in),
    }
    response = signed_in.post("/admin/foods/new", data=data)
    assert response.status_code == 303, response.text
    found = api.get("/v1/foods/search", params={"q": "khao suey"}).json()["results"]
    assert found[0]["code"] == "khausa" and found[0]["verified"] is False
    assert [e.detail["food"] for e in audit(db_session, "food_created")] == ["khausa"]
    # The same code cannot be added twice.
    data["csrf"] = csrf_of(signed_in)
    again = signed_in.post("/admin/foods/new", data=data)
    assert again.status_code == 400 and "already used" in again.text


def test_names_are_shown_escaped(signed_in, db_session):
    rice = food(db_session, "rice_plain")
    rice.notes = '<script>alert("x")</script>'
    rice.name_en = "<b>Rice</b>"
    db_session.commit()
    page = signed_in.get("/admin/foods/rice_plain").text
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert "&lt;b&gt;Rice&lt;/b&gt;" in signed_in.get("/admin/foods").text


def test_csv_download_matches_the_table(signed_in, db_session):
    response = signed_in.get("/admin/foods.csv")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 202
    units = load_units()
    for row in rows:
        spec, problems = parse_row(row, units)
        assert problems == [], (row["code"], problems)


def test_reseeding_keeps_admin_edits(signed_in, db_session):
    data = form_for(food(db_session, "rice_plain"), carbs_100g="26")
    data["csrf"] = csrf_of(signed_in, "/admin/foods/rice_plain")
    assert signed_in.post("/admin/foods/rice_plain", data=data).status_code == 303

    report = import_foods(db_session, parse_foods())
    assert report.kept_admin_edits == 1
    assert food(db_session, "rice_plain").carbs_100g == 26

    report = import_foods(db_session, parse_foods(), overwrite_admin_edits=True)
    assert report.kept_admin_edits == 0
    rice = food(db_session, "rice_plain")
    assert rice.carbs_100g == 28 and rice.edited_in_admin is False


def test_sign_out(signed_in):
    csrf = csrf_of(signed_in)
    response = signed_in.post("/admin/logout", data={"csrf": csrf})
    assert response.status_code == 303
    signed_in.cookies.clear()
    assert signed_in.get("/admin/foods").status_code == 303
