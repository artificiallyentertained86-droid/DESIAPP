"""The section 12 accuracy benchmark (DECISIONS D8.1 to D8.10).

Check the dataset only (no model calls, free):
    python -m scripts.benchmark --check
Run it (calls the vision model once or twice per photo):
    python -m scripts.benchmark
Score again with the answers of an earlier run (free; after food-table or rules changes):
    python -m scripts.benchmark --reuse-answers benchmark/results/2027-01-10_1200/answers
Write the current food codes for the people recording the meals:
    python -m scripts.benchmark --food-codes

In Docker: docker compose --profile tools run --rm benchmark [same options]
"""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.benchmark import dataset as ds
from app.benchmark.run import run
from app.core.config import REPO_ROOT, get_settings
from app.models.food import Food


def write_food_codes(session: Session, folder: Path) -> Path:
    path = folder / "food_codes.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as fh:  # -sig: Excel shows Urdu
        w = csv.writer(fh)
        w.writerow(["food_code", "name_en", "name_roman", "name_ur", "category", "portions"])
        for f in session.scalars(
            select(Food)
            .where(Food.active.is_(True), Food.owner_id.is_(None))
            .options(selectinload(Food.portions))
            .order_by(Food.category, Food.name_en)
        ):
            portions = ", ".join(f"{p.label_en} = {p.grams.normalize():f} g" for p in f.portions)
            w.writerow([f.code, f.name_en, f.name_roman, f.name_ur, f.category, portions])
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", type=Path, default=REPO_ROOT / "benchmark")
    parser.add_argument("--check", action="store_true", help="check the files; call no model")
    parser.add_argument("--reuse-answers", type=Path, help="answers/ folder of an earlier run")
    parser.add_argument("--out", type=Path, help="default: <folder>/results/<date_time>")
    parser.add_argument("--food-codes", action="store_true", help="write food_codes.csv")
    parser.add_argument(
        "--allow-fake", action="store_true", help="run with VISION_PROVIDER=fake (testing only)"
    )
    args = parser.parse_args(argv)

    from app.db.session import get_engine
    from app.vision.client import get_vision_client

    with Session(get_engine(), expire_on_commit=False) as session:
        if args.food_codes:
            print(f"Wrote {write_food_codes(session, args.folder)}")
            return 0
        codes = set(
            session.scalars(select(Food.code).where(Food.active.is_(True), Food.owner_id.is_(None)))
        )
        try:
            data = ds.load(args.folder, codes)
        except ds.DatasetError as exc:
            print(f"The dataset has {len(exc.problems)} problem(s):")
            for problem in exc.problems:
                print(f"  - {problem}")
            return 1
        parts = sum(len(m.components) for m in data.meals)
        judged = sum(m.expected_verdict is not None for m in data.meals)
        print(f"{len(data.meals)} meals, {parts} weighed foods, {judged} with a dietitian verdict.")
        if len(data.meals) < 100:
            print("Note: section 12 asks for at least 100 meals before launch.")
        if args.check:
            return 0
        if args.reuse_answers is None and get_settings().vision_provider == "fake":
            if not args.allow_fake:
                print(
                    "VISION_PROVIDER is 'fake': it returns the same lunch for every photo, so the "
                    "results would mean nothing. Set VISION_PROVIDER=anthropic, VISION_MODEL and "
                    "ANTHROPIC_API_KEY in .env (see README, M8)."
                )
                return 1
        out = args.out or args.folder / "results" / datetime.now().strftime("%Y-%m-%d_%H%M")
        client = None if args.reuse_answers else get_vision_client()
        summary = run(session, data, client, out, saved_answers=args.reuse_answers)

    print()
    for name, m in summary["measures"].items():
        value = "–" if m["value"] is None else f"{m['value'] * 100:.0f}%"
        met = {True: "met", False: "NOT met", None: "–"}[m["met"]]
        print(f"  {name:20} {value:>5}  target {m['target'] * 100:.0f}%  {met}")
    print(f"\nReport: {out / 'summary.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
