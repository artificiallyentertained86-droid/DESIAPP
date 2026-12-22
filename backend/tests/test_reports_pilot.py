"""M8 pilot: 'wrong result' reports, the photo hold, the review queue, pilot measures and the
invite list (spec section 12; DECISIONS D8.11 to D8.15)."""

import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.admin.auth import hash_password
from app.core.config import get_settings
from app.models.auth import AuditEvent
from app.models.meal import Scan
from app.models.report import ResultReport
from app.models.user import User
from tests.conftest import bearer
from tests.test_auth import sign_in
from tests.test_me import put_profile
from tests.test_scans_api import unchanged, upload

ROTI = [{"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 2}]
PASSWORD = "a long kitchen-scale password"


def report(api, scan=None, items=None, **extra):
    body = {
        "meal_type": "lunch",
        "items": items if items is not None else (unchanged(scan) if scan else ROTI),
        "reason": "wrong_amount",
        "comment": "It was one roti, not two",
        "consent": True,
        **({"scan_id": scan["id"]} if scan else {}),
        **extra,
    }
    return api.post("/v1/reports", json=body)


@pytest.fixture
def scanned(api):
    put_profile(api)
    return upload(api).json()


# ------------------------------------------------------------------ the report


def test_a_report_needs_consent(scanned, api):
    assert report(api, scanned, consent=False).status_code == 422
    body = {"meal_type": "lunch", "items": ROTI, "reason": "other"}
    assert api.post("/v1/reports", json=body).status_code == 422


def test_report_stores_what_the_server_computed(scanned, api, user, db_session):
    preview = api.post(
        f"/v1/scans/{scanned['id']}/confirm", json={"items": unchanged(scanned), "save": False}
    ).json()
    # Numbers sent by the phone are ignored; the server recomputes (D8.11).
    response = report(api, scanned, verdict="green", totals={"kcal": 1})
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "open"

    stored = db_session.get(ResultReport, uuid.UUID(response.json()["id"]))
    snap = stored.snapshot
    assert snap["verdict"]["code"] == preview["verdict"]["code"]
    assert snap["totals"]["kcal"] == preview["totals"]["kcal"]
    assert [i["food_code"] for i in snap["items"]] == ["roti_wheat", "chicken_karahi"]
    assert [i["food_code"] for i in snap["model_draft"]] == ["roti_wheat", "chicken_karahi"]
    assert snap["photo"] is True and snap["model"] == "scripted-test"
    assert stored.comment == "It was one roti, not two" and stored.user_id == user.id

    scan = db_session.get(Scan, uuid.UUID(scanned["id"]))
    assert scan.keep_until - datetime.now(UTC) > timedelta(days=89)  # photo held (D8.12)
    (event,) = db_session.scalars(select(AuditEvent).where(AuditEvent.event == "result_reported"))
    assert event.detail == {"reason": "wrong_amount"}


def test_a_saved_meal_can_still_be_reported(scanned, api):
    saved = api.post(f"/v1/scans/{scanned['id']}/confirm", json={"items": unchanged(scanned)})
    assert saved.status_code == 200
    assert report(api, scanned).status_code == 201
    # Saving twice is still refused.
    again = api.post(f"/v1/scans/{scanned['id']}/confirm", json={"items": unchanged(scanned)})
    assert again.status_code == 409


def test_a_meal_added_without_a_photo_can_be_reported(api, db_session):
    put_profile(api)
    response = report(api)
    assert response.status_code == 201
    snap = db_session.get(ResultReport, uuid.UUID(response.json()["id"])).snapshot
    assert snap["photo"] is False and "model_draft" not in snap


def test_nobody_can_report_someone_elses_scan(scanned, test_app, db_session):
    other = User(email="other@example.com", consent_at=datetime.now(UTC))
    db_session.add(other)
    db_session.flush()
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(other.id))
    put_profile(client)
    assert report(client, scanned).status_code == 404


def test_ten_reports_a_day_at_most(api):
    put_profile(api)
    codes = [report(api).status_code for _ in range(11)]
    assert codes[:10] == [201] * 10 and codes[10] == 429


def test_a_held_photo_survives_the_purge_until_reviewed(scanned, api, db_session, image_store):
    from app.jobs.purge import purge
    from app.reports.service import release_photo

    report_id = report(api, scanned).json()["id"]
    scan = db_session.get(Scan, uuid.UUID(scanned["id"]))
    scan.created_at = datetime.now(UTC) - timedelta(days=40)
    db_session.commit()

    assert purge(db_session, image_store).photos == 0
    assert db_session.get(Scan, scan.id).image_url is not None

    release_photo(db_session, db_session.get(ResultReport, uuid.UUID(report_id)))
    db_session.commit()
    assert purge(db_session, image_store).photos == 1


def test_export_has_reports_and_deletion_removes_them(scanned, api, user, db_session):
    report(api, scanned)
    exported = api.get("/v1/me/export").json()["wrong_result_reports"]
    assert [r["reason"] for r in exported] == ["wrong_amount"]
    assert api.delete("/v1/me").status_code == 204
    assert db_session.scalar(select(func.count()).select_from(ResultReport)) == 0


# ------------------------------------------------------------------ admin review


@pytest.fixture
def admin(test_app, monkeypatch) -> TestClient:
    monkeypatch.setattr(get_settings(), "admin_users", f"dietitian:{hash_password(PASSWORD)}")
    client = TestClient(test_app, raise_server_exceptions=False, follow_redirects=False)
    assert (
        client.post("/admin/login", data={"name": "dietitian", "password": PASSWORD}).status_code
        == 303
    )
    return client


def test_reviewers_see_the_report_without_the_email(scanned, api, user, admin, db_session):
    report_id = report(api, scanned).json()["id"]
    listing = admin.get("/admin/reports")
    assert listing.status_code == 200 and "Wrong amount" in listing.text
    assert user.email not in listing.text

    page = admin.get(f"/admin/reports/{report_id}")
    assert page.status_code == 200
    assert "It was one roti, not two" in page.text and user.email not in page.text
    assert f"/admin/reports/{report_id}/photo" in page.text
    photo = admin.get(f"/admin/reports/{report_id}/photo")
    assert photo.status_code == 200 and photo.content.startswith(b"\xff\xd8")
    assert photo.headers["cache-control"] == "no-store"

    stranger = TestClient(admin.app, raise_server_exceptions=False, follow_redirects=False)
    assert stranger.get(f"/admin/reports/{report_id}/photo").status_code == 303


def test_marking_reviewed_needs_csrf_and_releases_the_photo(scanned, api, admin, db_session):
    report_id = report(api, scanned).json()["id"]
    assert admin.post(f"/admin/reports/{report_id}", data={"note": "x"}).status_code == 403

    page = admin.get(f"/admin/reports/{report_id}").text
    csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
    response = admin.post(
        f"/admin/reports/{report_id}", data={"csrf": csrf, "note": "Roti portion fixed"}
    )
    assert response.status_code == 303

    stored = db_session.get(ResultReport, uuid.UUID(report_id))
    db_session.refresh(stored)
    assert (stored.status, stored.reviewed_by, stored.review_note) == (
        "reviewed",
        "dietitian",
        "Roti portion fixed",
    )
    assert db_session.get(Scan, uuid.UUID(scanned["id"])).keep_until is None
    assert "Roti portion fixed" in admin.get(f"/admin/reports/{report_id}").text


# ------------------------------------------------------------------ pilot measures


def test_pilot_measures(api, user, admin, db_session):
    from app.admin.review import pilot_measures

    put_profile(api)
    first = upload(api).json()
    items = unchanged(first)
    items[0]["grams"] = 40  # the user changed one item
    assert api.post(f"/v1/scans/{first['id']}/confirm", json={"items": items}).status_code == 200
    second = upload(api).json()
    api.post(f"/v1/scans/{second['id']}/confirm", json={"items": unchanged(second)})

    m = pilot_measures(db_session)
    (week,) = m["weeks"]
    assert (week["active_users"], week["new_users"], week["scans"]) == (1, 1, 2)
    assert week["edited_share"] == pytest.approx(1 / 4)
    assert week["median_minutes_to_saved"] is not None and week["median_minutes_to_saved"] < 5
    assert m["people"] == 1 and m["week_four"]["eligible"] == 0

    # Someone who started five weeks ago and scanned in their fourth week.
    for scan, days_ago in ((first, 35), (second, 10)):
        db_session.get(Scan, uuid.UUID(scan["id"])).created_at = datetime.now(UTC) - timedelta(
            days=days_ago
        )
    db_session.commit()
    assert pilot_measures(db_session)["week_four"] == {"eligible": 1, "scanning": 1}

    page = admin.get("/admin/pilot")
    assert page.status_code == 200 and "Still scanning in week 4" in page.text
    csv_text = admin.get("/admin/pilot.csv").text
    assert csv_text.startswith("week_starting,active_users")


# ------------------------------------------------------------------ invite list


def test_invite_list_limits_new_accounts(anon, sender, monkeypatch, db_session):
    monkeypatch.setattr(get_settings(), "signup_allowlist", "invited@example.com, @clinic.pk")
    refused = sign_in(anon, sender, email="stranger@example.com")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "not_invited"
    assert sign_in(anon, sender, email="Invited@Example.com").status_code == 200
    assert sign_in(anon, sender, email="dr.ali@clinic.pk").status_code == 200


def test_existing_accounts_always_sign_in(anon, sender, monkeypatch, db_session):
    db_session.add(User(email="early@example.com", consent_at=datetime.now(UTC)))
    db_session.commit()
    monkeypatch.setattr(get_settings(), "signup_allowlist", "@clinic.pk")
    assert sign_in(anon, sender, email="early@example.com").status_code == 200
