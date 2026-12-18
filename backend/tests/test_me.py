"""Profile, targets, clinician overrides and the under-18 / pregnancy block (sections 7, 8, 11)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models.auth import AuditEvent

YEAR = datetime.now(UTC).year


def profile(**overrides) -> dict:
    base = {
        "birth_year": YEAR - 40,
        "sex": "male",
        "height_cm": 175,
        "weight_kg": 80,
        "activity_level": "moderate",
        "diabetes_type": "type2",
        "goal": "maintain",
    }
    return {**base, **overrides}


def put_profile(api, **overrides):
    response = api.put("/v1/me/profile", json=profile(**overrides))
    assert response.status_code == 200, response.text
    return response.json()


def test_section_12_maintain_moderate(api):
    me = put_profile(api)
    t = me["targets"]
    assert (t["kcal_day"], t["carbs_g_day"], t["sugar_g_day"], t["fiber_g_day"]) == (
        2633, 296, 66, 37,
    )  # fmt: skip
    assert t["source"] == "calculated"
    assert t["floor_applied"] is False
    lunch = next(b for b in me["meal_budgets"] if b["meal_type"] == "lunch")
    assert (lunch["kcal"], lunch["carbs_g"]) == (790, 89)
    assert me["eligibility"]["eligible"] is True
    assert me["profile"]["age"] == 40
    assert me["rules_version"]


def test_section_12_weight_loss(api):
    me = put_profile(
        api, birth_year=YEAR - 50, sex="female", weight_kg=70, height_cm=160,
        activity_level="light", goal="lose",
    )  # fmt: skip
    assert (me["targets"]["kcal_day"], me["targets"]["carbs_g_day"]) == (1272, 143)


def test_section_12_safety_floor_shows_doctor_message(api):
    me = put_profile(
        api, birth_year=YEAR - 60, sex="female", weight_kg=50, height_cm=150,
        activity_level="sedentary", goal="lose",
    )  # fmt: skip
    assert me["targets"]["kcal_day"] == 1200
    assert me["targets"]["floor_applied"] is True
    assert me["warnings"][0]["code"] == "kcal_floor_applied"
    assert "doctor or dietitian" in me["warnings"][0]["message"]


def test_meal_budgets_include_ramadan_slots(api):
    me = put_profile(api)
    assert [b["meal_type"] for b in me["meal_budgets"]] == [
        "breakfast", "lunch", "dinner", "snack", "suhoor", "iftar", "night_snack",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"birth_year": YEAR - 17}, "under_18"),
        ({"birth_year": YEAR - 18}, "under_18"),  # may still be 17 (DECISIONS D2.9)
        ({"sex": "female", "is_pregnant": True}, "pregnant"),
        ({"sex": "female", "diabetes_type": "gestational"}, "pregnant"),
    ],
)
def test_blocked_profiles_get_no_targets(api, overrides, reason):
    me = put_profile(api, **overrides)
    assert me["eligibility"] == {
        "eligible": False,
        "reason": reason,
        "message": "This app is not set up for you yet. Please ask your doctor for a meal plan",
    }
    assert me["targets"] is None
    assert me["meal_budgets"] == []
    # The profile itself is saved, so the app can show and edit it.
    assert me["profile"] is not None


def test_nineteen_by_year_is_allowed(api):
    assert put_profile(api, birth_year=YEAR - 19)["eligibility"]["eligible"] is True


def test_block_lifts_when_profile_changes(api):
    put_profile(api, sex="female", is_pregnant=True)
    assert put_profile(api, sex="female", is_pregnant=False)["targets"] is not None


def test_male_cannot_be_marked_pregnant(api):
    response = api.put("/v1/me/profile", json=profile(is_pregnant=True))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize(
    "overrides",
    [
        {"height_cm": 300},
        {"weight_kg": 5},
        {"sex": "other"},
        {"goal": "bulk"},
        {"birth_year": 1800},
    ],
)
def test_profile_validation(api, overrides):
    response = api.put("/v1/me/profile", json=profile(**overrides))
    assert response.status_code == 422
    assert set(response.json()) == {"error"}


def test_language_can_be_changed_with_the_profile(api):
    assert put_profile(api, language="ur_roman")["user"]["language"] == "ur_roman"


def test_clinician_carb_target_replaces_only_carbs(api, db_session):
    before = put_profile(api)["targets"]
    response = api.put("/v1/me/targets", json={"carbs_g_day": 150})
    assert response.status_code == 200, response.text
    t = response.json()["targets"]
    assert t["carbs_g_day"] == 150
    assert t["kcal_day"] == before["kcal_day"]
    assert t["sugar_g_day"] == before["sugar_g_day"]
    assert t["source"] == "clinician"
    assert t["clinician_fields"] == ["carbs_g_day"]

    event = db_session.scalar(
        select(AuditEvent).where(AuditEvent.event == "clinician_targets_changed")
    )
    assert event.detail == {"set": ["carbs_g_day"], "cleared": []}


def test_clinician_value_survives_profile_change(api):
    put_profile(api)
    api.put("/v1/me/targets", json={"carbs_g_day": 150})
    me = put_profile(api, weight_kg=90)
    assert me["targets"]["carbs_g_day"] == 150
    assert me["targets"]["kcal_day"] > 2633  # calories recalculated for the new weight


def test_clinician_value_can_be_cleared(api):
    calculated = put_profile(api)["targets"]["carbs_g_day"]
    api.put("/v1/me/targets", json={"carbs_g_day": 150})
    t = api.put("/v1/me/targets", json={"clear": ["carbs_g_day"]}).json()["targets"]
    assert t["carbs_g_day"] == calculated
    assert t["source"] == "calculated"


def test_clinician_meal_carb_cap_limits_meal_budgets(api):
    put_profile(api)
    me = api.put("/v1/me/targets", json={"carbs_g_meal_max": 60}).json()
    lunch = next(b for b in me["meal_budgets"] if b["meal_type"] == "lunch")
    assert lunch["carbs_g"] == 60


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"kcal_day": 500}, 422, "validation_error"),
        ({"carbs_g_day": 900}, 422, "validation_error"),
        ({}, 422, "validation_error"),
        ({"carbs_g_day": 150, "clear": ["carbs_g_day"]}, 422, "validation_error"),
        ({"clear": ["weight"]}, 422, "validation_error"),
    ],
)
def test_clinician_target_validation(api, body, status, code):
    put_profile(api)
    response = api.put("/v1/me/targets", json=body)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_targets_need_a_profile_first(api):
    response = api.put("/v1/me/targets", json={"carbs_g_day": 150})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "profile_required"


def test_blocked_users_cannot_enter_targets(api):
    put_profile(api, birth_year=YEAR - 16)
    response = api.put("/v1/me/targets", json={"carbs_g_day": 150})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_eligible"


def test_users_only_see_their_own_profile(api, test_app, db_session):
    from fastapi.testclient import TestClient

    from app.models.user import User
    from tests.conftest import bearer

    put_profile(api, weight_kg=95)
    other = User(email="other@example.com")
    db_session.add(other)
    db_session.flush()
    client = TestClient(test_app, raise_server_exceptions=False)
    me = client.get("/v1/me", headers=bearer(other.id)).json()
    assert me["profile"] is None
    assert me["user"]["email"] == "other@example.com"
