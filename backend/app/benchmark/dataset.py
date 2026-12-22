"""The benchmark dataset: weighed meals, their photos and the dietitian's verdicts (D8.1).

benchmark/
  meals.csv        meal_id, photo, meal_type, setting, expected_verdict, notes
  components.csv   meal_id, food_code, grams, oil, notes
  profile.yaml     the reference person the dietitian judged the meals for
  photos/          the photos named in meals.csv
"""

import csv
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

from app.core.constants import MEAL_TYPES

MEAL_COLUMNS = ["meal_id", "photo", "meal_type", "setting", "expected_verdict", "notes"]
COMPONENT_COLUMNS = ["meal_id", "food_code", "grams", "oil", "notes"]
VERDICTS = {"green", "yellow", "red"}
OIL = {"low", "medium", "high"}
SETTINGS = {"home", "restaurant", "street", "other"}

DEFAULT_PROFILE = {
    # Section 12's first test case (D8.2). The clinician may change it before the run.
    "age": 40,
    "sex": "male",
    "height_cm": 175,
    "weight_kg": 80,
    "activity_level": "moderate",
    "diabetes_type": "type2",
    "goal": "maintain",
    "uses_insulin": False,
}


@dataclass
class Component:
    food_code: str
    grams: Decimal
    oil: str | None = None


@dataclass
class BenchmarkMeal:
    meal_id: str
    photo: Path
    meal_type: str
    setting: str
    expected_verdict: str | None
    notes: str = ""
    components: list[Component] = field(default_factory=list)


@dataclass
class Dataset:
    folder: Path
    meals: list[BenchmarkMeal]
    profile: dict


class DatasetError(ValueError):
    """Problems in the dataset, listed by file and row so they can be fixed in one pass."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


def _rows(path: Path, columns: list[str], problems: list[str]) -> list[tuple[int, dict]]:
    if not path.exists():
        problems.append(f"{path.name}: file missing")
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:  # -sig: Excel's UTF-8 files
        reader = csv.DictReader(fh)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            problems.append(f"{path.name}: missing columns {', '.join(missing)}")
            return []
        return [
            (n, {k: (v or "").strip() for k, v in row.items() if k})
            for n, row in enumerate(reader, start=2)
            if any((v or "").strip() for v in row.values())
        ]


def load_profile(folder: Path) -> dict:
    path = folder / "profile.yaml"
    profile = dict(DEFAULT_PROFILE)
    if path.exists():
        profile.update(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
    return profile


def load(folder: Path, food_codes: set[str]) -> Dataset:
    """Read and check the whole dataset; raises DatasetError listing every problem."""
    problems: list[str] = []
    meals: dict[str, BenchmarkMeal] = {}
    for n, row in _rows(folder / "meals.csv", MEAL_COLUMNS, problems):
        where = f"meals.csv row {n}"
        meal_id = row["meal_id"]
        if not meal_id:
            problems.append(f"{where}: meal_id is empty")
            continue
        if meal_id in meals:
            problems.append(f"{where}: meal_id {meal_id} appears twice")
            continue
        photo = folder / "photos" / row["photo"]
        if not row["photo"] or not photo.is_file():
            problems.append(f"{where}: photo '{row['photo']}' not found in photos/")
        meal_type = row["meal_type"].lower() or "lunch"
        if meal_type not in MEAL_TYPES:
            problems.append(f"{where}: meal_type '{meal_type}' is not one of {sorted(MEAL_TYPES)}")
        setting = row["setting"].lower() or "home"
        if setting not in SETTINGS:
            problems.append(f"{where}: setting '{setting}' is not one of {sorted(SETTINGS)}")
        expected = row["expected_verdict"].lower() or None
        if expected is not None and expected not in VERDICTS:
            problems.append(f"{where}: expected_verdict '{expected}' is not green, yellow or red")
        meals[meal_id] = BenchmarkMeal(
            meal_id, photo, meal_type, setting, expected, row.get("notes", "")
        )

    for n, row in _rows(folder / "components.csv", COMPONENT_COLUMNS, problems):
        where = f"components.csv row {n}"
        meal = meals.get(row["meal_id"])
        if meal is None:
            problems.append(f"{where}: meal_id '{row['meal_id']}' is not in meals.csv")
            continue
        if row["food_code"] not in food_codes:
            problems.append(
                f"{where}: food_code '{row['food_code']}' is not in the food table "
                "(see food_codes.csv)"
            )
        try:
            grams = Decimal(row["grams"])
            if not 0 < grams <= 2000:
                raise InvalidOperation
        except InvalidOperation:
            problems.append(f"{where}: grams '{row['grams']}' must be a number from 1 to 2000")
            continue
        oil = row["oil"].lower() or None
        if oil is not None and oil not in OIL:
            problems.append(f"{where}: oil '{oil}' is not low, medium or high")
        meal.components.append(Component(row["food_code"], grams, oil))

    for meal in meals.values():
        if not meal.components:
            problems.append(f"meals.csv: meal {meal.meal_id} has no rows in components.csv")
    if not meals and not problems:
        problems.append("meals.csv has no meals yet")
    if problems:
        raise DatasetError(problems)
    return Dataset(folder, list(meals.values()), load_profile(folder))
