"""The importer rejects bad rows (writing nothing) and updates the database by code."""

import csv
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.foods.seed import REQUIRED_COLUMNS, SeedError, import_foods, load_units, parse_foods
from app.models.food import Food, FoodAlias, FoodPortion

UNITS = load_units()
GOOD_ROW = {
    "code": "test_roti",
    "name_en": "Test roti",
    "name_roman": "test roti",
    "name_ur": "ٹیسٹ روٹی",
    "category": "breads",
    "kcal_100g": "266",
    "carbs_100g": "46",
    "sugar_100g": "1.5",
    "fiber_100g": "7",
    "protein_100g": "9",
    "fat_100g": "3.5",
    "sodium_mg_100g": "250",
    "gi": "62",
    "fat_adjustable": "no",
    "is_fallback": "no",
    "verified": "no",
    "portions": "roti:40*",
    "aliases_en": "",
    "aliases_roman": "",
    "aliases_ur": "",
    "data_source": "test",
    "notes": "",
}


def _write_csv(path: Path, rows: list[dict]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _errors_for(tmp_path, **changes) -> list[str]:
    row = {**GOOD_ROW, **changes}
    with pytest.raises(SeedError) as caught:
        parse_foods(_write_csv(tmp_path / "foods.csv", [row]), UNITS)
    # The one-row file also lacks fallbacks; keep only the row's own problems.
    return [e for e in caught.value.errors if e.startswith("Row 2")]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"code": "Bad Code"}, "code must be lower case"),
        ({"category": "pizza"}, "category 'pizza'"),
        ({"sugar_100g": "50"}, "sugar_100g 50 is more than carbs_100g"),
        ({"kcal_100g": "600"}, "does not match the macros"),
        ({"carbs_100g": "abc"}, "carbs_100g must be a number"),
        ({"fat_100g": "120"}, "fat_100g 120 is outside"),
        ({"gi": "200"}, "gi must be between"),
        ({"portions": "roti:40"}, "exactly one default portion"),
        ({"portions": "bucket:400*"}, "unknown portion unit 'bucket'"),
        ({"portions": ""}, "at least one portion"),
        ({"name_ur": "roti"}, "name_ur must be in Urdu script"),
        ({"verified": "maybe"}, "verified must be yes or no"),
    ],
)
def test_bad_rows_are_reported_with_row_number(tmp_path, changes, expected):
    errors = _errors_for(tmp_path, **changes)
    assert any(expected in e for e in errors), errors


def test_alias_used_by_two_foods_is_rejected(tmp_path):
    second = {**GOOD_ROW, "code": "test_naan", "name_en": "Test naan", "name_roman": "test naan",
              "name_ur": "ٹیسٹ نان", "aliases_en": "Test-Roti"}  # fmt: skip
    with pytest.raises(SeedError) as caught:
        parse_foods(_write_csv(tmp_path / "foods.csv", [GOOD_ROW, second]), UNITS)
    assert any("also used by test_roti" in e for e in caught.value.errors)


def test_missing_fallback_is_reported(tmp_path):
    with pytest.raises(SeedError) as caught:
        parse_foods(_write_csv(tmp_path / "foods.csv", [GOOD_ROW]), UNITS)
    assert "Category rice_dishes has no fallback row (is_fallback = yes)" in caught.value.errors


def test_seed_imports_every_food_with_portions_and_aliases(db_session):
    foods = db_session.scalar(select(func.count()).select_from(Food).where(Food.active))
    assert foods >= 200
    without_default = db_session.scalar(
        select(func.count())
        .select_from(Food)
        .where(~Food.portions.any(FoodPortion.is_default.is_(True)))
    )
    assert without_default == 0
    assert db_session.scalar(select(func.count()).select_from(FoodAlias)) > 3 * foods


def test_reimport_updates_in_place_without_duplicates(db_session):
    before = db_session.scalar(select(func.count()).select_from(FoodAlias))
    foods = parse_foods(units=UNITS)
    report = import_foods(db_session, foods, UNITS)
    assert report.created == 0
    assert report.updated == len(foods)
    assert db_session.scalar(select(func.count()).select_from(FoodAlias)) == before


def test_edited_value_and_verified_flag_are_applied(db_session):
    foods = parse_foods(units=UNITS)
    roti = next(f for f in foods if f.code == "roti_wheat")
    roti.verified = True
    roti.nutrients["sodium_mg_100g"] = roti.nutrients["sodium_mg_100g"] + 10
    import_foods(db_session, foods, UNITS)
    stored = db_session.scalar(select(Food).where(Food.code == "roti_wheat"))
    assert stored.verified is True
    assert stored.sodium_mg_100g == roti.nutrients["sodium_mg_100g"]


def test_food_removed_from_csv_becomes_inactive_not_deleted(db_session):
    foods = [f for f in parse_foods(units=UNITS) if f.code != "jalebi"]
    report = import_foods(db_session, foods, UNITS)
    assert report.deactivated == 1
    jalebi = db_session.scalar(select(Food).where(Food.code == "jalebi"))
    assert jalebi is not None and jalebi.active is False

    # Adding it back makes it active again.
    import_foods(db_session, parse_foods(units=UNITS), UNITS)
    db_session.refresh(jalebi)
    assert jalebi.active is True


def test_dry_run_command_checks_the_real_csv(capsys):
    from app.foods.seed import main

    assert main(["--dry-run"]) == 0
    assert "no problems found" in capsys.readouterr().out
