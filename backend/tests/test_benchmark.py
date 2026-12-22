"""The M8 accuracy benchmark kit (spec section 12; DECISIONS D8.1 to D8.10)."""

import csv
import json

import pytest
from sqlalchemy import func, select

from app.benchmark import dataset as ds
from app.benchmark.run import BENCHMARK_EMAIL, percentile, run, wilson
from app.models.food import Food
from app.models.meal import MealLog, Scan
from app.models.user import User
from tests.conftest import LUNCH_REPLY, ScriptedVision
from tests.test_scans_api import jpeg


def write(folder, meals, components, profile=None):
    (folder / "photos").mkdir(parents=True, exist_ok=True)
    with (folder / "meals.csv").open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(ds.MEAL_COLUMNS)
        w.writerows(meals)
    with (folder / "components.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(ds.COMPONENT_COLUMNS)
        w.writerows(components)
    if profile:
        (folder / "profile.yaml").write_text(profile)
    for meal in meals:
        if meal[1]:
            (folder / "photos" / meal[1]).write_bytes(jpeg())


@pytest.fixture
def codes(db_session):
    return set(db_session.scalars(select(Food.code)))


@pytest.fixture
def three_meals(tmp_path):
    write(
        tmp_path,
        [
            ["m1", "m1.jpg", "lunch", "home", "green", "roti and karahi"],
            ["m2", "m2.jpg", "lunch", "restaurant", "red", "rice"],
            ["m3", "m3.jpg", "dinner", "home", "", "model fails"],
        ],
        [
            ["m1", "roti_wheat", "80", "", ""],
            ["m1", "chicken_karahi", "180", "high", ""],
            ["m2", "rice_plain", "300", "", ""],
            ["m3", "daal_mash", "200", "", ""],
        ],
    )
    return tmp_path


# ------------------------------------------------------------------ dataset


def test_dataset_problems_are_listed_together(tmp_path, codes):
    write(
        tmp_path,
        [
            ["a", "a.jpg", "lunch", "home", "purple", ""],
            ["a", "a.jpg", "lunch", "home", "", ""],
            ["b", "", "brunch", "space", "", ""],
            ["c", "c.jpg", "lunch", "home", "", ""],
        ],
        [
            ["a", "pizza_margherita", "100", "", ""],
            ["a", "roti_wheat", "lots", "", ""],
            ["a", "roti_wheat", "40", "extra", ""],
            ["z", "roti_wheat", "40", "", ""],
        ],
    )
    with pytest.raises(ds.DatasetError) as error:
        ds.load(tmp_path, codes)
    text = "\n".join(error.value.problems)
    for expected in [
        "expected_verdict 'purple'",
        "meal_id a appears twice",
        "photo '' not found",
        "meal_type 'brunch'",
        "setting 'space'",
        "food_code 'pizza_margherita' is not in the food table",
        "grams 'lots'",
        "oil 'extra'",
        "meal_id 'z' is not in meals.csv",
        "meal b has no rows",
        "meal c has no rows",
    ]:
        assert expected in text, expected


def test_a_good_dataset_loads(three_meals, codes):
    data = ds.load(three_meals, codes)
    assert [m.meal_id for m in data.meals] == ["m1", "m2", "m3"]
    assert data.meals[0].components[1].oil == "high"
    assert data.meals[2].expected_verdict is None
    assert data.profile["weight_kg"] == 80  # section 12's reference person by default


def test_profile_and_targets_can_be_changed(three_meals, codes):
    (three_meals / "profile.yaml").write_text(
        "age: 55\nsex: female\nweight_kg: 70\ntargets:\n  verdict_agrees: 0.9\n"
    )
    profile = ds.load(three_meals, codes).profile
    assert (profile["age"], profile["sex"], profile["height_cm"]) == (55, "female", 175)
    assert profile["targets"] == {"verdict_agrees": 0.9}


# ------------------------------------------------------------------ the run


def test_run_scores_the_app_against_weighed_meals(three_meals, codes, db_session):
    vision = ScriptedVision()
    vision.script = [LUNCH_REPLY, LUNCH_REPLY, RuntimeError("down"), RuntimeError("down")]
    out = three_meals / "results" / "first"
    summary = run(db_session, ds.load(three_meals, codes), vision, out, progress=lambda _: None)

    m = summary["measures"]
    assert m["food_identified"]["count"] == 2 and m["food_identified"]["n"] == 4
    assert m["verdict_agrees"]["n"] == 2  # m3 has no dietitian verdict
    assert m["red_shown_green"]["n"] == 1
    assert summary["extra"]["failed_scans"] == 1
    assert summary["run"]["models"] == {"scripted-test": 2}

    meals = {r["meal_id"]: r for r in csv.DictReader((out / "meals.csv").read_text().splitlines())}
    assert meals["m1"]["status"] == "ready" and float(meals["m1"]["kcal_error"]) < 0.35
    assert meals["m3"]["status"] == "failed" and meals["m3"]["kcal_error"] == "1.00"
    assert meals["m3"]["app_verdict"] == ""
    parts = list(csv.DictReader((out / "components.csv").read_text().splitlines()))
    assert [p["found"] for p in parts] == ["True", "True", "False", "False"]
    assert (out / "summary.md").read_text().startswith("# DesiPlate accuracy benchmark")
    assert json.loads((out / "answers" / "m1.json").read_text())[0]["raw"] == LUNCH_REPLY


def test_the_benchmark_leaves_nothing_in_the_database(three_meals, codes, db_session):
    run(db_session, ds.load(three_meals, codes), ScriptedVision(), three_meals / "r",
        progress=lambda _: None)  # fmt: skip
    user = db_session.scalar(select(User).where(User.email == BENCHMARK_EMAIL))
    assert db_session.scalar(select(func.count()).where(Scan.user_id == user.id)) == 0
    assert db_session.scalar(select(func.count()).where(MealLog.user_id == user.id)) == 0


def test_saved_answers_score_again_without_the_model(three_meals, codes, db_session):
    data = ds.load(three_meals, codes)
    first = run(db_session, data, ScriptedVision(), three_meals / "a", progress=lambda _: None)

    class NoModel:
        def analyze(self, *_):
            raise AssertionError("the model must not be called")

    again = run(
        db_session,
        data,
        NoModel(),
        three_meals / "b",
        saved_answers=three_meals / "a" / "answers",
        progress=lambda _: None,
    )
    assert again["measures"] == first["measures"]
    assert again["run"]["reused_answers"] is True
    assert (three_meals / "b" / "answers" / "m2.json").exists()


def test_near_misses_are_reported_but_do_not_count(tmp_path, codes, db_session):
    write(
        tmp_path,
        [["q", "q.jpg", "lunch", "home", "", ""]],
        [["q", "roti_wheat", "80", "", ""], ["q", "chicken_handi", "180", "", ""]],
    )
    summary = run(db_session, ds.load(tmp_path, codes), ScriptedVision(), tmp_path / "r",
                  progress=lambda _: None)  # fmt: skip
    assert summary["measures"]["food_identified"]["count"] == 1
    assert summary["extra"]["near_misses"] == 1
    weakest = {w["food_code"]: w for w in summary["weakest_foods"]}
    assert weakest["chicken_handi"]["named_instead"] == "chicken_karahi ×1"


def test_a_photo_that_cannot_be_read_counts_as_wrong(tmp_path, codes, db_session):
    write(tmp_path, [["x", "x.jpg", "lunch", "home", "", ""]], [["x", "roti_wheat", "80", "", ""]])
    (tmp_path / "photos" / "x.jpg").write_bytes(b"not a photo")
    summary = run(db_session, ds.load(tmp_path, codes), ScriptedVision(), tmp_path / "r",
                  progress=lambda _: None)  # fmt: skip
    assert summary["measures"]["median_kcal_error"]["value"] == 1.0
    assert summary["extra"]["failed_scans"] == 1


# ------------------------------------------------------------------ statistics


def test_wilson_range():
    low, high = wilson(85, 100)
    assert 0.76 < low < 0.78 and 0.90 < high < 0.92
    assert wilson(0, 0) == (0.0, 1.0)
    assert wilson(0, 10)[0] == 0.0


def test_percentile():
    assert percentile([0.1, 0.2, 0.3, 0.4, 0.5], 0.5) == 0.3
    assert percentile(list(range(11)), 0.9) == pytest.approx(9.0)
    assert percentile([], 0.9) is None


def test_targets_are_judged_the_right_way(three_meals, codes, db_session):
    (three_meals / "profile.yaml").write_text("targets:\n  food_identified: 0.5\n")
    summary = run(db_session, ds.load(three_meals, codes), ScriptedVision(), three_meals / "r",
                  progress=lambda _: None)  # fmt: skip
    measure = summary["measures"]["food_identified"]
    assert measure["value"] == 0.5 and measure["target"] == 0.5 and measure["met"] is True
