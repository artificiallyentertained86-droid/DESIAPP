"""Food table importer: reads data/foods_seed.csv, checks every row, then writes all or nothing.

Usage (from backend/):
    python -m app.foods.seed              import or update foods from the CSV
    python -m app.foods.seed --dry-run    check the CSV only; write nothing
    python -m app.foods.seed --if-empty   import only when the foods table is empty (used on start)
"""

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import REPO_ROOT
from app.core.constants import FOOD_CATEGORIES
from app.foods.normalize import normalize
from app.models.food import Food, FoodAlias, FoodPortion

DEFAULT_FOODS_CSV = REPO_ROOT / "data" / "foods_seed.csv"
DEFAULT_UNITS_CSV = REPO_ROOT / "data" / "portion_units.csv"

REQUIRED_COLUMNS = (
    "code", "name_en", "name_roman", "name_ur", "category",
    "kcal_100g", "carbs_100g", "sugar_100g", "fiber_100g", "protein_100g", "fat_100g",
    "sodium_mg_100g", "gi", "fat_adjustable", "is_fallback", "verified",
    "portions", "aliases_en", "aliases_roman", "aliases_ur", "data_source", "notes",
)  # fmt: skip
_CODE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_URDU_SCRIPT = re.compile(r"[\u0600-\u06ff]")
_YES_NO = {"yes": True, "no": False}

# Allowed ranges per 100 g as eaten.
_RANGES = {
    "kcal_100g": (0, 900),
    "carbs_100g": (0, 100),
    "sugar_100g": (0, 100),
    "fiber_100g": (0, 50),
    "protein_100g": (0, 100),
    "fat_100g": (0, 100),
    "sodium_mg_100g": (0, 40000),
}
# Energy check: stated kcal must be within this of 4C + 4P + 9F + 2 fibre (DECISIONS D1.3).
ENERGY_TOLERANCE_PCT = Decimal("0.15")
ENERGY_TOLERANCE_KCAL = Decimal("25")


class SeedError(Exception):
    def __init__(self, errors: list[str]) -> None:
        super().__init__(f"{len(errors)} problem(s) in the seed data")
        self.errors = errors


@dataclass(frozen=True)
class UnitLabels:
    en: str
    ur: str
    roman: str


@dataclass
class PortionSpec:
    unit: str
    grams: Decimal
    is_default: bool


@dataclass
class FoodSpec:
    code: str
    name_en: str
    name_ur: str
    name_roman: str
    category: str
    nutrients: dict[str, Decimal]
    gi: int | None
    fat_adjustable: bool
    is_fallback: bool
    verified: bool
    data_source: str
    notes: str | None
    portions: list[PortionSpec]
    aliases: list[tuple[str, str]] = field(default_factory=list)  # (text, language)


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    deactivated: int = 0
    total: int = 0
    kept_admin_edits: int = 0  # foods changed in the admin page, left as they are (D7.13)


def load_units(path: Path = DEFAULT_UNITS_CSV) -> dict[str, UnitLabels]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    units = {}
    for row in rows:
        unit = (row.get("unit") or "").strip()
        if unit:
            units[unit] = UnitLabels(
                en=row["label_en"].strip(),
                ur=row["label_ur"].strip(),
                roman=row["label_roman"].strip(),
            )
    return units


def _split(cell: str) -> list[str]:
    return [part.strip() for part in (cell or "").split("|") if part.strip()]


def _parse_portions(
    cell: str, units: dict[str, UnitLabels], problems: list[str]
) -> list[PortionSpec]:
    portions: list[PortionSpec] = []
    for part in _split(cell):
        is_default = part.endswith("*")
        part = part.rstrip("*")
        unit, _, grams_text = part.partition(":")
        unit = unit.strip()
        if unit not in units:
            problems.append(f"unknown portion unit '{unit}' (add it to portion_units.csv)")
            continue
        try:
            grams = Decimal(grams_text.strip())
        except InvalidOperation:
            problems.append(f"portion '{part}' needs grams, for example katori:150")
            continue
        if not (0 < grams <= 2000):
            problems.append(f"portion '{part}' grams must be above 0 and at most 2000")
            continue
        if any(p.unit == unit for p in portions):
            problems.append(f"portion unit '{unit}' listed twice")
            continue
        portions.append(PortionSpec(unit=unit, grams=grams, is_default=is_default))
    if not portions:
        problems.append("needs at least one portion, for example roti:40*")
    elif sum(p.is_default for p in portions) != 1:
        problems.append("needs exactly one default portion, marked with *")
    return portions


def _parse_row(row: dict[str, str], units: dict[str, UnitLabels], problems: list[str]) -> FoodSpec:
    text = {k: (row.get(k) or "").strip() for k in REQUIRED_COLUMNS}

    if not _CODE.match(text["code"]):
        problems.append("code must be lower case letters, digits and _ (for example roti_wheat)")
    for name in ("name_en", "name_roman", "name_ur", "data_source"):
        if not text[name]:
            problems.append(f"{name} is empty")
    if text["name_ur"] and not _URDU_SCRIPT.search(text["name_ur"]):
        problems.append("name_ur must be in Urdu script")
    if text["category"] not in FOOD_CATEGORIES:
        problems.append(
            f"category '{text['category']}' is not one of: {', '.join(FOOD_CATEGORIES)}"
        )

    nutrients: dict[str, Decimal] = {}
    for column, (low, high) in _RANGES.items():
        try:
            value = Decimal(text[column])
        except InvalidOperation:
            problems.append(f"{column} must be a number")
            continue
        if not (low <= value <= high):
            problems.append(f"{column} {value} is outside {low} to {high}")
        nutrients[column] = value

    if len(nutrients) == len(_RANGES):
        c, s = nutrients["carbs_100g"], nutrients["sugar_100g"]
        p, f, fb = nutrients["protein_100g"], nutrients["fat_100g"], nutrients["fiber_100g"]
        if s > c:
            problems.append(f"sugar_100g {s} is more than carbs_100g {c}")
        if c + p + f + fb > Decimal("100.5"):
            problems.append("carbs + protein + fat + fibre add up to more than 100 g")
        expected = 4 * c + 4 * p + 9 * f + 2 * fb
        allowed = max(ENERGY_TOLERANCE_KCAL, expected * ENERGY_TOLERANCE_PCT)
        if abs(nutrients["kcal_100g"] - expected) > allowed:
            problems.append(
                f"kcal_100g {nutrients['kcal_100g']} does not match the macros "
                f"(expected about {expected:.0f})"
            )

    gi = None
    if text["gi"]:
        try:
            gi = int(text["gi"])
            if not (1 <= gi <= 110):
                problems.append("gi must be between 1 and 110, or empty")
        except ValueError:
            problems.append("gi must be a whole number, or empty")

    flags = {}
    for name in ("fat_adjustable", "is_fallback", "verified"):
        value = text[name].lower()
        if value not in _YES_NO:
            problems.append(f"{name} must be yes or no")
        flags[name] = _YES_NO.get(value, False)

    portions = _parse_portions(text["portions"], units, problems)

    aliases: list[tuple[str, str]] = [
        (text["name_en"], "en"),
        (text["name_roman"], "ur_roman"),
        (text["name_ur"], "ur"),
    ]
    aliases += [(a, "en") for a in _split(text["aliases_en"])]
    aliases += [(a, "ur_roman") for a in _split(text["aliases_roman"])]
    aliases += [(a, "ur") for a in _split(text["aliases_ur"])]

    return FoodSpec(
        code=text["code"],
        name_en=text["name_en"],
        name_ur=text["name_ur"],
        name_roman=text["name_roman"],
        category=text["category"],
        nutrients=nutrients,
        gi=gi,
        fat_adjustable=flags["fat_adjustable"],
        is_fallback=flags["is_fallback"],
        verified=flags["verified"],
        data_source=text["data_source"],
        notes=text["notes"] or None,
        portions=portions,
        aliases=aliases,
    )


def parse_foods(
    foods_csv: Path = DEFAULT_FOODS_CSV, units: dict[str, UnitLabels] | None = None
) -> list[FoodSpec]:
    """Read and check the whole CSV. Raises SeedError listing every problem with its row number."""
    units = units if units is not None else load_units()
    errors: list[str] = []
    foods: list[FoodSpec] = []

    with foods_csv.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise SeedError([f"Missing columns: {', '.join(missing)}"])
        rows = list(reader)

    seen_codes: dict[str, int] = {}
    owner_of_name: dict[str, str] = {}
    fallback_categories: dict[str, str] = {}

    for line, row in enumerate(rows, start=2):  # line 1 is the header
        problems: list[str] = []
        spec = _parse_row(row, units, problems)
        label = f"Row {line} ({spec.code or 'no code'})"

        if spec.code in seen_codes:
            problems.append(f"code also used on row {seen_codes[spec.code]}")
        seen_codes.setdefault(spec.code, line)

        # Deduplicate this food's names, then make sure no other food uses the same name.
        unique: dict[str, tuple[str, str]] = {}
        for alias_text, language in spec.aliases:
            norm = normalize(alias_text)
            if not norm:
                problems.append(f"alias '{alias_text}' has no letters")
                continue
            unique.setdefault(norm, (alias_text, language))
        for norm in unique:
            other = owner_of_name.get(norm)
            if other and other != spec.code:
                problems.append(f"name or alias '{unique[norm][0]}' is also used by {other}")
            owner_of_name.setdefault(norm, spec.code)
        spec.aliases = list(unique.values())

        if spec.is_fallback:
            if spec.category in fallback_categories:
                problems.append(
                    f"second fallback for {spec.category} "
                    f"(first is {fallback_categories[spec.category]})"
                )
            fallback_categories.setdefault(spec.category, spec.code)

        errors += [f"{label}: {p}" for p in problems]
        foods.append(spec)

    for category in FOOD_CATEGORIES:
        if foods and category not in fallback_categories:
            errors.append(f"Category {category} has no fallback row (is_fallback = yes)")
    if errors:
        raise SeedError(errors)
    return foods


def parse_row(row: dict[str, str], units: dict[str, UnitLabels]) -> tuple[FoodSpec, list[str]]:
    """Check one food given as CSV cells (the admin page uses this too). Returns problems."""
    problems: list[str] = []
    spec = _parse_row(row, units, problems)
    return spec, problems


def apply_spec(session: Session, food: Food, spec: FoodSpec, units: dict[str, UnitLabels]) -> None:
    """Copy a checked food onto its row, replacing its names, aliases and portions."""
    food.code = spec.code
    food.name_en = spec.name_en
    food.name_ur = spec.name_ur
    food.name_roman = spec.name_roman
    food.category = spec.category
    for column, value in spec.nutrients.items():
        setattr(food, column, value)
    food.gi = spec.gi
    food.fat_adjustable = spec.fat_adjustable
    food.is_fallback = spec.is_fallback
    food.verified = spec.verified
    food.data_source = spec.data_source
    food.notes = spec.notes

    food.aliases.clear()
    food.portions.clear()
    session.flush()  # remove old rows before re-adding (unique constraints)
    seen: set[str] = set()
    for text, language in spec.aliases:
        norm = normalize(text)
        if norm and norm not in seen:  # one search name per spelling
            seen.add(norm)
            food.aliases.append(FoodAlias(alias=text, alias_norm=norm, language=language))
    food.portions.extend(
        FoodPortion(
            unit=p.unit,
            label_en=units[p.unit].en,
            label_ur=units[p.unit].ur,
            label_roman=units[p.unit].roman,
            grams=p.grams,
            is_default=p.is_default,
        )
        for p in spec.portions
    )


def _number(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value.normalize(), "f") if value == value.to_integral() else str(value)


def food_row(food: Food) -> dict[str, str]:
    """A food as CSV cells in the seed format (the reverse of parse_row)."""
    own = {food.name_en, food.name_roman, food.name_ur}

    def extra(language: str) -> str:
        return "|".join(
            a.alias for a in food.aliases if a.language == language and a.alias not in own
        )

    yes = {True: "yes", False: "no"}
    return {
        "code": food.code,
        "name_en": food.name_en,
        "name_roman": food.name_roman,
        "name_ur": food.name_ur,
        "category": food.category,
        **{column: _number(getattr(food, column)) for column in _RANGES},
        "gi": "" if food.gi is None else str(food.gi),
        "fat_adjustable": yes[food.fat_adjustable],
        "is_fallback": yes[food.is_fallback],
        "verified": yes[food.verified],
        "portions": "|".join(
            f"{p.unit}:{_number(p.grams)}{'*' if p.is_default else ''}" for p in food.portions
        ),
        "aliases_en": extra("en"),
        "aliases_roman": extra("ur_roman"),
        "aliases_ur": extra("ur"),
        "data_source": food.data_source,
        "notes": food.notes or "",
    }


def import_foods(
    session: Session,
    foods: list[FoodSpec],
    units: dict[str, UnitLabels] | None = None,
    *,
    overwrite_admin_edits: bool = False,
) -> ImportReport:
    """Create or update foods by code. Foods missing from the CSV become inactive.

    Foods changed in the admin page are left alone unless `overwrite_admin_edits` (D7.13).
    Does not commit: the caller commits, so a failure leaves the database unchanged.
    """
    units = units if units is not None else load_units()
    existing = {
        food.code: food
        for food in session.scalars(
            # Shared foods only: users' own foods (D9.1) are never touched by an import.
            select(Food)
            .where(Food.owner_id.is_(None))
            .options(selectinload(Food.aliases), selectinload(Food.portions))
        )
    }
    report = ImportReport(total=len(foods))

    for spec in foods:
        food = existing.get(spec.code)
        if food is None:
            food = Food(code=spec.code)
            session.add(food)
            report.created += 1
        elif food.edited_in_admin and not overwrite_admin_edits:
            report.kept_admin_edits += 1
            continue
        else:
            report.updated += 1
            food.edited_in_admin = False
            food.verified_by = food.verified_at = None
        apply_spec(session, food, spec, units)
        food.active = True

    in_csv = {spec.code for spec in foods}
    for code, food in existing.items():
        if food.edited_in_admin and not overwrite_admin_edits:
            continue  # added or changed in the admin page: not the CSV's to switch off
        if code not in in_csv and food.active:
            food.active = False
            report.deactivated += 1

    session.flush()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import the DesiPlate food table from CSV.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_FOODS_CSV)
    parser.add_argument("--units", type=Path, default=DEFAULT_UNITS_CSV)
    parser.add_argument("--dry-run", action="store_true", help="check the CSV only")
    parser.add_argument("--if-empty", action="store_true", help="skip if foods already exist")
    parser.add_argument(
        "--overwrite-admin-edits",
        action="store_true",
        help="also replace foods changed in the admin page (D7.13)",
    )
    args = parser.parse_args(argv)

    try:
        units = load_units(args.units)
        foods = parse_foods(args.csv, units)
    except SeedError as exc:
        print(f"Seed data has {len(exc.errors)} problem(s); nothing was imported:")
        for error in exc.errors:
            print(f"  - {error}")
        return 1
    print(f"Checked {len(foods)} foods: no problems found.")
    if args.dry_run:
        return 0

    from app.db.session import get_engine

    with Session(get_engine()) as session:
        if args.if_empty and session.scalar(select(func.count()).select_from(Food)):
            print("Foods already exist; skipping import (--if-empty).")
            return 0
        report = import_foods(
            session, foods, units, overwrite_admin_edits=args.overwrite_admin_edits
        )
        session.commit()
    print(
        f"Imported {report.total} foods: {report.created} created, {report.updated} updated, "
        f"{report.deactivated} marked inactive."
    )
    if report.kept_admin_edits:
        print(
            f"{report.kept_admin_edits} foods changed in the admin page were kept "
            "(use --overwrite-admin-edits to replace them)."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
