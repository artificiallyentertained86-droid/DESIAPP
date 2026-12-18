"""POST /v1/scans, GET /v1/scans/{id}, POST /v1/scans/{id}/confirm (sections 6, 7, 8, 12)."""

import io
import uuid

import pytest
from PIL import Image
from sqlalchemy import select

from app.models.meal import MealLog, ScanItem
from tests.conftest import DeferredRunner
from tests.test_me import put_profile


def jpeg(size=(1600, 1200), color=(190, 140, 60)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG")
    return out.getvalue()


def upload(api, data=None, meal_type="lunch", filename="meal.jpg"):
    return api.post(
        "/v1/scans",
        files={"image": (filename, data if data is not None else jpeg(), "image/jpeg")},
        data={"meal_type": meal_type},
    )


def unchanged(scan) -> list[dict]:
    """Confirm body items exactly as the draft gave them."""
    return [
        {"food_code": i["food"]["code"], "grams": i["grams"], "fat_level": i["fat_level"],
         "scan_item_id": i["id"]}
        for i in scan["items"]
    ]  # fmt: skip


@pytest.fixture
def ready(api):
    put_profile(api)
    return api


def test_upload_returns_a_draft(ready, image_store):
    response = upload(ready)
    assert response.status_code == 200, response.text
    scan = response.json()
    assert scan["status"] == "ready"
    assert [i["food"]["code"] for i in scan["items"]] == ["roti_wheat", "chicken_karahi"]
    roti, karahi = scan["items"]
    assert (roti["grams"], roti["portion_unit"], roti["portion_count"]) == (80.0, "roti", 2.0)
    assert roti["flagged"] is False
    assert karahi["flagged"] is True and karahi["flag_reasons"] == ["low_confidence"]
    assert karahi["fat_level"] == "high"
    assert karahi["food"]["portions"]  # for the portion stepper
    # The model's own words never reach the app (section 11).
    assert "detected_name" not in roti and "Two rotis" not in response.text


def test_stored_photo_is_small_and_has_no_metadata(ready, db_session, image_store):
    scan = upload(ready).json()
    from app.models.meal import Scan

    stored = db_session.get(Scan, uuid.UUID(scan["id"]))
    image = Image.open(io.BytesIO(image_store.load(stored.image_url)))
    assert max(image.size) == 1024 and not image.getexif()


def test_section_12_uncertainty_through_confirm(ready):
    """The low-confidence karahi, left unchanged, makes the meal an estimate at 1.25x."""
    scan = upload(ready).json()
    meal = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": unchanged(scan)}).json()
    v = meal["verdict"]
    assert v["is_estimate"] is True
    assert v["note_codes"][0] == "estimate"
    low, high = v["kcal_range"]
    assert high == round(low * 1.25) or abs(high - low * 1.25) <= 1
    assert meal["saved"] is True


def test_edited_flagged_item_is_no_longer_uncertain(ready):
    scan = upload(ready).json()
    items = unchanged(scan)
    items[1]["grams"] = 150  # the user corrected the karahi portion
    meal = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": items}).json()
    assert meal["verdict"]["is_estimate"] is False


def test_user_can_swap_food_and_add_items(ready, db_session):
    scan = upload(ready).json()
    items = unchanged(scan)
    items[1] = {
        "food_code": "daal_chana",
        "portion_unit": "katori",
        "scan_item_id": items[1]["scan_item_id"],
    }
    items.append({"food_code": "raita", "portion_unit": "small_bowl"})
    meal = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": items}).json()
    assert [i["food_code"] for i in meal["items"]] == ["roti_wheat", "daal_chana", "raita"]
    edited = db_session.scalars(select(ScanItem).where(ScanItem.scan_id == uuid.UUID(scan["id"])))
    assert [s.user_edited for s in sorted(edited, key=lambda s: s.position)] == [False, True]


def test_confirm_logs_the_meal_once(ready, db_session):
    scan = upload(ready).json()
    url = f"/v1/scans/{scan['id']}/confirm"
    preview = ready.post(url, json={"items": unchanged(scan), "save": False}).json()
    assert preview["saved"] is False
    first = ready.post(url, json={"items": unchanged(scan)})
    assert first.status_code == 200
    again = ready.post(url, json={"items": unchanged(scan)})
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_confirmed"

    log = db_session.scalar(select(MealLog).where(MealLog.scan_id == uuid.UUID(scan["id"])))
    assert log is not None
    assert ready.get(f"/v1/scans/{scan['id']}").json()["confirmed_meal_id"] == str(log.id)


def test_slow_model_answers_202_then_poll(test_app, ready, db_session):
    from app.vision.runner import get_scan_runner

    slow = DeferredRunner(db_session)
    test_app.dependency_overrides[get_scan_runner] = lambda: slow
    response = upload(ready)
    assert response.status_code == 202
    scan = response.json()
    assert scan["status"] == "pending" and scan["items"] == []

    early = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": [
        {"food_code": "rice_plain", "grams": 100}]})  # fmt: skip
    assert early.json()["error"]["code"] == "scan_not_ready"

    slow.finish()
    polled = ready.get(f"/v1/scans/{scan['id']}").json()
    assert polled["status"] == "ready" and len(polled["items"]) == 2


def test_not_food_photo(ready, vision):
    vision.script = [{"not_food": True, "items": []}]
    scan = upload(ready).json()
    assert scan["status"] == "ready" and scan["not_food"] is True and scan["items"] == []


def test_bad_model_output_needs_manual_entry_and_can_still_be_confirmed(ready, vision):
    vision.script = ["no json", "still no json"]
    scan = upload(ready).json()
    assert scan["status"] == "needs_manual_entry"
    manual = [{"food_code": "rice_plain", "portion_unit": "plate_small"}]
    meal = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": manual})
    assert meal.status_code == 200 and meal.json()["verdict"]["is_estimate"] is False


def test_model_down_marks_failed(ready, vision):
    vision.script = [ConnectionError("no network")]
    scan = upload(ready).json()
    assert (scan["status"], scan["error_code"]) == ("failed", "model_unavailable")


def test_unknown_food_gets_a_fallback_and_a_flag(ready, vision):
    unknown = {
        "food_id": "unknown",
        "category": "sweets",
        "description": "green sweet",
        "portion_unit": "piece",
        "portion_count": 2,
        "confidence": 0.7,
        "size_confidence": "medium",
    }
    vision.script = [{"not_food": False, "items": [unknown]}]
    (item,) = upload(ready).json()["items"]
    assert item["food"]["code"] == "generic_sweet" and item["is_unknown"] is True
    assert item["flag_reasons"] == ["not_recognised"] and item["grams"] == 80.0


@pytest.mark.parametrize(
    ("data", "status", "code"),
    [(b"hello", 422, "invalid_image"), (b"", 422, "invalid_image")],
)
def test_bad_uploads(ready, data, status, code):
    response = upload(ready, data=data)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_too_large_upload(ready, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    response = upload(ready)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_daily_scan_limit(ready, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "scans_per_day", 2)
    assert upload(ready).status_code == 200
    assert upload(ready).status_code == 200
    third = upload(ready)
    assert third.status_code == 429 and third.json()["error"]["code"] == "scan_limit_reached"


def test_scanning_needs_a_profile(api):
    assert upload(api).json()["error"]["code"] == "profile_required"


def test_confirm_rejects_items_from_another_scan(ready):
    first, second = upload(ready).json(), upload(ready).json()
    items = unchanged(first)
    response = ready.post(f"/v1/scans/{second['id']}/confirm", json={"items": items})
    assert response.status_code == 422


def test_other_users_cannot_see_or_confirm_a_scan(ready, test_app, db_session):
    from fastapi.testclient import TestClient

    from app.models.user import User
    from tests.conftest import bearer

    scan = upload(ready).json()
    other = User(email="nosy@example.com")
    db_session.add(other)
    db_session.flush()
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(other.id))
    assert client.get(f"/v1/scans/{scan['id']}").status_code == 404
    put_profile(client)
    assert client.post(f"/v1/scans/{scan['id']}/confirm",
                       json={"items": unchanged(scan)}).status_code == 404  # fmt: skip


def test_scans_need_sign_in(anon):
    assert upload(anon).status_code == 401


def test_m4_twenty_photos_go_from_upload_to_verdict(ready, vision):
    """M4 'done when': 20 sample photos go from upload to verdict; bad model output never
    crashes. Uses the scripted model, with bad answers mixed in."""
    for n in range(20):
        if n % 5 == 4:
            vision.script = ["garbage", {"oops": True}]  # needs manual entry
        scan = upload(ready, data=jpeg(color=(n * 10, 100, 50))).json()
        items = unchanged(scan) or [{"food_code": "rice_plain", "portion_unit": "plate_small"}]
        meal = ready.post(f"/v1/scans/{scan['id']}/confirm", json={"items": items})
        assert meal.status_code == 200, (n, meal.text)
        assert meal.json()["verdict"]["code"] in {"green", "yellow", "red"}
    assert len(ready.get("/v1/meals").json()["meals"]) == 20


def test_scan_folder_script(db_session, tmp_path):
    from scripts.scan_folder import run_folder
    from tests.conftest import ScriptedVision

    folder = tmp_path / "photos"
    folder.mkdir()
    for n in range(20):
        (folder / f"meal_{n:02}.jpg").write_bytes(jpeg((800, 600), (n * 12, 90, 40)))
    (folder / "notes.txt").write_text("not a photo")
    (folder / "broken.jpg").write_bytes(b"broken")
    rows = run_folder(db_session, folder, ScriptedVision(), tmp_path / "out.csv")
    assert len(rows) == 21
    judged = [r for r in rows if r["verdict"]]
    assert len(judged) == 20 and all(r["estimate"] is True for r in judged)
    assert next(r for r in rows if r["file"] == "broken.jpg")["status"].startswith("bad_photo")
    assert (tmp_path / "out.csv").read_text().count("\n") == 22
