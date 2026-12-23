"""Run a folder of meal photos through the full pipeline and write a CSV (D4.15).

Each photo is scanned, its draft confirmed unchanged, and judged for a reference user
(section 12: male, 40 y, 80 kg, 175 cm, moderate, maintain) as if it were their only meal
that day. Nothing goes into anyone's diary. Use it for the M4 check and the M8 benchmark.

Usage (from backend/, with the database running):
    VISION_PROVIDER=anthropic VISION_MODEL=... ANTHROPIC_API_KEY=... \
        python -m scripts.scan_folder ~/meal-photos --meal-type lunch --out results.csv
"""

import argparse
import csv
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.meal import Scan
from app.models.user import Profile, User
from app.vision.client import VisionClient, get_vision_client
from app.vision.images import prepare_image
from app.vision.process import analyze_scan

PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
BENCHMARK_EMAIL = "benchmark@desiplate.local"
COLUMNS = [
    "file", "status", "foods", "flagged_items", "kcal", "carbs_g", "sugar_g", "verdict",
    "estimate", "reasons", "model",
]  # fmt: skip


def benchmark_user(session: Session) -> User:
    user = session.scalar(select(User).where(User.email == BENCHMARK_EMAIL))
    if user is None:
        user = User(email=BENCHMARK_EMAIL, consent_at=datetime.now(UTC))
        session.add(user)
        session.flush()
    if session.scalar(select(Profile).where(Profile.user_id == user.id)) is None:
        session.add(
            Profile(
                user_id=user.id, birth_year=datetime.now(UTC).year - 40, sex="male",
                height_cm=Decimal(175), weight_kg=Decimal(80), activity_level="moderate",
                diabetes_type="type2", goal="maintain",
            )
        )  # fmt: skip
        session.flush()
    return user


def run_folder(
    session: Session, folder: Path, client: VisionClient, out: Path, meal_type: str = "lunch"
) -> list[dict]:
    from app.meals.service import resolve_items
    from app.scans.service import confirm_scan
    from app.schemas.scan import ConfirmIn, ConfirmItemIn

    user = benchmark_user(session)
    photos = sorted(p for p in folder.iterdir() if p.suffix.lower() in PHOTO_TYPES)
    rows = []
    for path in photos:
        row = dict.fromkeys(COLUMNS, "")
        row["file"] = path.name
        try:
            image = prepare_image(path.read_bytes())
        except Exception as exc:  # noqa: BLE001 - report the photo and go on
            row["status"] = f"bad_photo: {getattr(exc, 'code', exc)}"
            rows.append(row)
            continue
        scan = Scan(
            user_id=user.id, taken_at=datetime.now(UTC), meal_type=meal_type, status="pending"
        )
        session.add(scan)
        session.flush()
        analyze_scan(session, scan.id, image, client)
        row.update(status=scan.status, model=scan.model_name or "")
        row["foods"] = "; ".join(f"{i.food.code} {i.grams:g} g" for i in scan.items)
        row["flagged_items"] = sum(i.flagged for i in scan.items)
        if scan.items:
            body = ConfirmIn(
                items=[
                    ConfirmItemIn(food_code=i.food.code, grams=i.grams, fat_level=i.fat_level,
                                  scan_item_id=i.id)
                    for i in scan.items
                ],
                save=False,
            )  # fmt: skip
            resolve_items(session, user, body.items)  # same checks the app's confirm runs
            meal = confirm_scan(session, user, scan.id, body)
            row.update(
                kcal=meal.totals.kcal, carbs_g=meal.totals.carbs_g, sugar_g=meal.totals.sugar_g,
                verdict=meal.verdict.code, estimate=meal.verdict.is_estimate,
                reasons=" | ".join(meal.verdict.reasons),
            )  # fmt: skip
        rows.append(row)

    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--meal-type", default="lunch")
    parser.add_argument("--out", type=Path, default=Path("scan_results.csv"))
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        print(f"Not a folder: {args.folder}")
        return 1

    from app.db.session import get_engine

    with Session(get_engine(), expire_on_commit=False) as session:
        rows = run_folder(session, args.folder, get_vision_client(), args.out, args.meal_type)
        session.commit()
    judged = [r for r in rows if r["verdict"]]
    print(f"{len(rows)} photos, {len(judged)} judged. Results: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
