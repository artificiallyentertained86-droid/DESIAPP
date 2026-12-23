"""Run the benchmark: every photo through the app's own scan path, unchanged, then score
it against the weighed meal and the dietitian (spec section 12; DECISIONS D8.3 to D8.10).
"""

import hashlib
import json
import math
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.benchmark.dataset import BenchmarkMeal, Dataset
from app.core.errors import AppError
from app.meals.service import log_meal
from app.models.food import Food
from app.models.meal import Scan
from app.models.user import Profile, User
from app.rules.config import get_rules
from app.scans.service import confirm_scan
from app.schemas.meal import ManualMealIn, MealItemIn
from app.schemas.scan import ConfirmIn, ConfirmItemIn
from app.vision.client import VisionClient, VisionReply, system_prompt
from app.vision.images import prepare_image
from app.vision.process import analyze_scan

BENCHMARK_EMAIL = "benchmark@desiplate.local"

# Section 12's proposed targets; profile.yaml may change them (Q19).
DEFAULT_TARGETS = {
    "food_identified": 0.85,  # at least
    "median_kcal_error": 0.20,  # at most
    "p90_kcal_error": 0.40,  # at most
    "verdict_agrees": 0.85,  # at least
    "red_shown_green": 0.02,  # under
}


# ------------------------------------------------------------------ model answers


class RecordingClient:
    """Calls the real model and keeps its raw answers, so the run can be scored again free."""

    def __init__(self, inner: VisionClient) -> None:
        self.inner = inner
        self.replies: list[dict] = []

    def analyze(self, image_jpeg, foods) -> VisionReply:
        reply = self.inner.analyze(image_jpeg, foods)
        self.replies.append({"raw": reply.raw, "model_name": reply.model_name})
        return reply


class ReplayClient:
    """Gives back answers saved by an earlier run (--reuse-answers), in the same order."""

    def __init__(self, replies: list[dict]) -> None:
        self.replies = list(replies)

    def analyze(self, image_jpeg, foods) -> VisionReply:
        if not self.replies:
            raise RuntimeError("no saved answer left for this photo")
        reply = self.replies.pop(0)
        return VisionReply(raw=reply["raw"], model_name=reply["model_name"])


# ------------------------------------------------------------------ results


@dataclass
class ComponentResult:
    meal_id: str
    food_code: str
    category: str
    true_grams: float
    found: bool
    near_miss: str | None = None  # same-category food the model named instead
    app_grams: float | None = None

    @property
    def portion_error(self) -> float | None:
        if not self.found or self.app_grams is None:
            return None
        return abs(self.app_grams - self.true_grams) / self.true_grams


@dataclass
class MealResult:
    meal_id: str
    setting: str
    meal_type: str
    expected_verdict: str | None
    status: str  # ready, not_food, needs_manual_entry, failed, bad_photo
    app_foods: list[tuple[str, float]] = field(default_factory=list)
    flagged_items: int = 0
    app_kcal: float | None = None
    app_carbs: float | None = None
    app_verdict: str | None = None
    is_estimate: bool = False
    true_kcal: float = 0.0
    true_carbs: float = 0.0
    truth_verdict: str | None = None

    @property
    def kcal_error(self) -> float:
        """No answer from the app counts as fully wrong (the user gets nothing useful)."""
        if self.app_kcal is None or self.true_kcal <= 0:
            return 1.0
        return abs(self.app_kcal - self.true_kcal) / self.true_kcal


def _reference_user(session: Session, profile: dict) -> User:
    user = session.scalar(select(User).where(User.email == BENCHMARK_EMAIL))
    if user is None:
        user = User(email=BENCHMARK_EMAIL, consent_at=datetime.now(UTC))
        session.add(user)
        session.flush()
    stored = session.scalar(select(Profile).where(Profile.user_id == user.id))
    if stored is None:
        stored = Profile(user_id=user.id)
        session.add(stored)
    stored.birth_year = datetime.now(UTC).year - int(profile["age"])
    stored.sex = profile["sex"]
    stored.height_cm = Decimal(str(profile["height_cm"]))
    stored.weight_kg = Decimal(str(profile["weight_kg"]))
    stored.activity_level = profile["activity_level"]
    stored.diabetes_type = profile["diabetes_type"]
    stored.goal = profile["goal"]
    stored.uses_insulin = bool(profile.get("uses_insulin", False))
    stored.is_pregnant = False
    _clear_scans(session, user)
    return user


def _clear_scans(session: Session, user: User) -> None:
    # The benchmark's scans are not anyone's data: none stay in the database (D8.3).
    session.execute(delete(Scan).where(Scan.user_id == user.id))
    session.commit()


def _truth(session: Session, user: User, meal: BenchmarkMeal, foods: dict[str, Food]):
    items = [
        MealItemIn(
            food_code=c.food_code,
            grams=c.grams,
            fat_level=c.oil if c.oil and foods[c.food_code].fat_adjustable else None,
        )
        for c in meal.components
    ]
    return log_meal(session, user, ManualMealIn(meal_type=meal.meal_type, items=items, save=False))


def _match(meal: BenchmarkMeal, app_foods: list[tuple[str, float]], foods: dict[str, Food]):
    """Each food the model named can match one weighed component (D8.5)."""
    remaining = list(app_foods)
    results = []
    for c in meal.components:
        found = next((f for f in remaining if f[0] == c.food_code), None)
        result = ComponentResult(
            meal.meal_id, c.food_code, foods[c.food_code].category, float(c.grams), found=False
        )
        if found:
            remaining.remove(found)
            result.found, result.app_grams = True, found[1]
        results.append(result)
    for result in results:  # near misses only from what no component claimed
        if result.found:
            continue
        near = next((f for f in remaining if foods[f[0]].category == result.category), None)
        if near:
            remaining.remove(near)
            result.near_miss = near[0]
    return results


def run_meal(
    session: Session,
    user: User,
    meal: BenchmarkMeal,
    client: VisionClient,
    foods: dict[str, Food],
) -> tuple[MealResult, list[ComponentResult]]:
    truth = _truth(session, user, meal, foods)
    result = MealResult(
        meal.meal_id,
        meal.setting,
        meal.meal_type,
        meal.expected_verdict,
        status="bad_photo",
        true_kcal=float(truth.totals.kcal),
        true_carbs=float(truth.totals.carbs_g),
        truth_verdict=truth.verdict.code,
    )
    try:
        image = prepare_image(meal.photo.read_bytes())
    except (AppError, OSError):
        return result, _match(meal, [], foods)

    scan = Scan(
        user_id=user.id, taken_at=datetime.now(UTC), meal_type=meal.meal_type, status="pending"
    )
    session.add(scan)
    session.flush()
    analyze_scan(session, scan.id, image, client)  # the app's own path, one retry
    session.refresh(scan)
    result.status = "not_food" if scan.not_food else scan.status
    result.app_foods = [(i.food.code, float(i.grams)) for i in scan.items]
    result.flagged_items = sum(i.flagged for i in scan.items)
    if scan.status == "ready" and scan.items:
        body = ConfirmIn(
            items=[
                ConfirmItemIn(
                    food_code=i.food.code, grams=i.grams, fat_level=i.fat_level, scan_item_id=i.id
                )
                for i in scan.items
            ],
            save=False,  # confirmed unchanged, never saved (D8.3)
        )
        app = confirm_scan(session, user, scan.id, body)
        result.app_kcal = float(app.totals.kcal)
        result.app_carbs = float(app.totals.carbs_g)
        result.app_verdict = app.verdict.code
        result.is_estimate = app.verdict.is_estimate
    return result, _match(meal, result.app_foods, foods)


# ------------------------------------------------------------------ scoring


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% range for a share (D8.8)."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * q
    low, high = math.floor(k), math.ceil(k)
    return ordered[low] + (ordered[high] - ordered[low]) * (k - low)


def share(successes: int, n: int) -> dict:
    low, high = wilson(successes, n)
    return {"value": successes / n if n else None, "n": n, "count": successes, "range": [low, high]}


def score(meals: list[MealResult], components: list[ComponentResult], targets: dict) -> dict:
    judged = [m for m in meals if m.expected_verdict]
    red = [m for m in judged if m.expected_verdict == "red"]
    errors = [m.kcal_error for m in meals]
    measures = {
        "food_identified": share(sum(c.found for c in components), len(components)),
        "median_kcal_error": {"value": statistics.median(errors) if errors else None},
        "p90_kcal_error": {"value": percentile(errors, 0.9)},
        "verdict_agrees": share(
            sum(m.app_verdict == m.expected_verdict for m in judged), len(judged)
        ),
        "red_shown_green": share(sum(m.app_verdict == "green" for m in red), len(red)),
    }
    for name, measure in measures.items():
        value, target = measure["value"], targets[name]
        if value is None:
            measure["met"] = None
        elif name in {"food_identified", "verdict_agrees"}:
            measure["met"] = value >= target
        elif name == "red_shown_green":
            measure["met"] = value < target
        else:
            measure["met"] = value <= target
        measure["target"] = target

    by_food: dict[str, dict] = defaultdict(
        lambda: {"seen": 0, "found": 0, "near": Counter(), "err": []}
    )
    for c in components:
        f = by_food[c.food_code]
        f["seen"] += 1
        f["found"] += c.found
        if c.near_miss:
            f["near"][c.near_miss] += 1
        if c.portion_error is not None:
            f["err"].append(c.portion_error)
    weakest = sorted(
        (
            {
                "food_code": code,
                "seen": f["seen"],
                "missed": f["seen"] - f["found"],
                "named_instead": ", ".join(f"{k} ×{v}" for k, v in f["near"].most_common(3)),
                "median_portion_error": statistics.median(f["err"]) if f["err"] else None,
            }
            for code, f in by_food.items()
        ),
        key=lambda w: (-w["missed"], -(w["median_portion_error"] or 0)),
    )
    return {
        "measures": measures,
        "extra": {
            "meals": len(meals),
            "judged_by_dietitian": len(judged),
            "failed_scans": sum(m.status != "ready" for m in meals),
            "near_misses": sum(c.near_miss is not None for c in components),
            "red_shown_green_of_all_meals": share(
                sum(m.app_verdict == "green" for m in red), len(judged)
            ),
            "truth_agrees_with_dietitian": share(
                sum(m.truth_verdict == m.expected_verdict for m in judged), len(judged)
            ),
            "by_setting": {
                setting: {
                    "meals": len(group),
                    "median_kcal_error": statistics.median([m.kcal_error for m in group]),
                }
                for setting, group in _group(meals, "setting").items()
            },
        },
        "weakest_foods": weakest[:15],
    }


def _group(meals: list[MealResult], attr: str) -> dict[str, list[MealResult]]:
    groups: dict[str, list[MealResult]] = defaultdict(list)
    for m in meals:
        groups[getattr(m, attr)].append(m)
    return dict(groups)


# ------------------------------------------------------------------ the whole run


def versions(session: Session) -> dict:
    count, latest = session.execute(
        select(func.count(), func.max(Food.updated_at)).where(
            Food.active.is_(True), Food.owner_id.is_(None)
        )
    ).one()
    return {
        "prompt": hashlib.sha256(system_prompt().encode()).hexdigest()[:12],
        "rules": get_rules().version,
        "food_table": hashlib.sha256(f"{count}:{latest}".encode()).hexdigest()[:12],
    }


def run(
    session: Session,
    dataset: Dataset,
    client: VisionClient | None,
    out: Path,
    *,
    saved_answers: Path | None = None,
    progress=print,
) -> dict:
    """Run every meal and write the report into `out` (D8.9: answers saved for re-scoring)."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "answers").mkdir(exist_ok=True)
    user = _reference_user(session, dataset.profile)
    foods = {f.code: f for f in session.scalars(select(Food).where(Food.owner_id.is_(None)))}
    meal_results: list[MealResult] = []
    component_results: list[ComponentResult] = []
    models: Counter = Counter()

    for n, meal in enumerate(dataset.meals, start=1):
        if saved_answers is not None:
            path = saved_answers / f"{meal.meal_id}.json"
            replies = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
            meal_client: VisionClient = ReplayClient(replies)
        else:
            meal_client = RecordingClient(client)
        result, matched = run_meal(session, user, meal, meal_client, foods)
        replies = getattr(meal_client, "replies", None)
        if isinstance(meal_client, RecordingClient):
            (out / "answers" / f"{meal.meal_id}.json").write_text(
                json.dumps(replies, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            models.update(r["model_name"] for r in replies)
        elif saved_answers is not None:
            src = saved_answers / f"{meal.meal_id}.json"
            if src.exists():
                (out / "answers" / src.name).write_text(src.read_text(encoding="utf-8"))
                models.update(r["model_name"] for r in json.loads(src.read_text(encoding="utf-8")))
        meal_results.append(result)
        component_results.extend(matched)
        progress(
            f"[{n}/{len(dataset.meals)}] {meal.meal_id}: {result.status}, "
            f"{result.app_verdict or '-'} (dietitian {meal.expected_verdict or '-'})"
        )

    _clear_scans(session, user)
    targets = DEFAULT_TARGETS | (dataset.profile.get("targets") or {})
    summary = score(meal_results, component_results, targets)
    summary["run"] = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "models": dict(models),
        "reused_answers": saved_answers is not None,
        "profile": {k: v for k, v in dataset.profile.items() if k != "targets"},
        **versions(session),
    }
    _write(out, meal_results, component_results, summary)
    return summary


# ------------------------------------------------------------------ files


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _pct(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.0f}%"


def _write(out: Path, meals: list[MealResult], components: list[ComponentResult], summary: dict):
    import csv

    with (out / "meals.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["meal_id", "setting", "status", "app_foods", "flagged_items", "true_kcal",
                    "app_kcal", "kcal_error", "true_carbs", "app_carbs", "dietitian_verdict",
                    "app_verdict", "truth_verdict", "estimate"])  # fmt: skip
        for m in meals:
            w.writerow([
                m.meal_id, m.setting, m.status,
                "; ".join(f"{c} {g:g} g" for c, g in m.app_foods), m.flagged_items,
                round(m.true_kcal), "" if m.app_kcal is None else round(m.app_kcal),
                f"{m.kcal_error:.2f}", round(m.true_carbs, 1),
                "" if m.app_carbs is None else round(m.app_carbs, 1),
                m.expected_verdict or "", m.app_verdict or "", m.truth_verdict or "",
                m.is_estimate,
            ])  # fmt: skip
    with (out / "components.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["meal_id", "food_code", "true_grams", "found", "app_grams", "portion_error",
                    "named_instead"])  # fmt: skip
        for c in components:
            w.writerow([
                c.meal_id, c.food_code, c.true_grams, c.found,
                "" if c.app_grams is None else c.app_grams,
                "" if c.portion_error is None else f"{c.portion_error:.2f}", c.near_miss or "",
            ])  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (out / "summary.md").write_text(report(summary, meals), encoding="utf-8")


LABELS = {
    "food_identified": ("Food identified correctly (share of items)", "at least"),
    "median_kcal_error": ("Median calorie error versus weighed meal", "at most"),
    "p90_kcal_error": ("90th percentile calorie error", "at most"),
    "verdict_agrees": ("Verdict agrees with the dietitian", "at least"),
    "red_shown_green": ("Red meals shown as green (of red meals)", "under"),
}


def report(summary: dict, meals: list[MealResult]) -> str:
    run_info, extra = summary["run"], summary["extra"]
    lines = [
        "# DesiPlate accuracy benchmark",
        "",
        f"Run {run_info['at']} · {extra['meals']} meals · "
        f"{extra['judged_by_dietitian']} with a dietitian verdict · "
        f"model {', '.join(run_info['models']) or '–'}"
        f"{' (saved answers reused)' if run_info['reused_answers'] else ''}",
        f"Prompt {run_info['prompt']} · rules {run_info['rules']} · "
        f"food table {run_info['food_table']}",
        "",
        "## Section 12 targets",
        "",
        "| Measure | Result | 95% range | Target | Met |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, (label, how) in LABELS.items():
        m = summary["measures"][name]
        rng = m.get("range")
        rng_text = f"{_pct(rng[0])} to {_pct(rng[1])} (n={m['n']})" if rng else "–"
        met = {True: "✅ yes", False: "❌ no", None: "–"}[m["met"]]
        lines.append(
            f"| {label} | {_pct(m['value'])} | {rng_text} | {how} {_pct(m['target'])} | {met} |"
        )
    truth = extra["truth_agrees_with_dietitian"]
    lines += [
        "",
        "## What else to know",
        "",
        f"- Scans that gave no usable answer (failed, not food, needed manual entry, bad photo): "
        f"{extra['failed_scans']}. They count as fully wrong.",
        f"- Foods named in the same category instead of the right one (near misses): "
        f"{extra['near_misses']}.",
        f"- Red meals shown as green, as a share of all judged meals: "
        f"{_pct(extra['red_shown_green_of_all_meals']['value'])}.",
        f"- The rules engine applied to the **weighed** food agrees with the dietitian in "
        f"{_pct(truth['value'])} of meals. Where it disagrees, the rules or targets need the "
        "clinician's review, whatever the photo model does (D8.4).",
        "- Median calorie error by setting: "
        + ", ".join(
            f"{k} {_pct(v['median_kcal_error'])} ({_count(v['meals'], 'meal')})"
            for k, v in extra["by_setting"].items()
        ),
        "",
        "## Weakest foods",
        "",
        "| Food | Seen | Missed | Named instead | Median portion error |",
        "| --- | --- | --- | --- | --- |",
    ]
    for w in summary["weakest_foods"]:
        lines.append(
            f"| {w['food_code']} | {w['seen']} | {w['missed']} | "
            f"{w['named_instead'] or '–'} | {_pct(w['median_portion_error'])} |"
        )
    worst = sorted(meals, key=lambda m: -m.kcal_error)[:10]
    lines += [
        "",
        "## Largest calorie errors",
        "",
        "| Meal | Weighed kcal | App kcal | Error | App foods |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in worst:
        foods = "; ".join(c for c, _ in m.app_foods) or m.status
        app = "–" if m.app_kcal is None else round(m.app_kcal)
        lines.append(
            f"| {m.meal_id} | {round(m.true_kcal)} | {app} | {_pct(m.kcal_error)} | {foods} |"
        )
    harmful = [m for m in meals if m.expected_verdict == "red" and m.app_verdict == "green"]
    lines += ["", "## Red meals shown as green", ""]
    lines += [
        f"- {m.meal_id}: app foods {'; '.join(c for c, _ in m.app_foods)}" for m in harmful
    ] or ["None."]
    rules = [m for m in meals if m.expected_verdict and m.truth_verdict != m.expected_verdict]
    lines += ["", "## Meals where the rules disagree with the dietitian (weighed food)", ""]
    lines += [
        f"- {m.meal_id}: dietitian {m.expected_verdict}, rules {m.truth_verdict}" for m in rules
    ] or ["None."]
    lines += [
        "",
        "Files: `meals.csv` (per meal), `components.csv` (per weighed food), "
        "`answers/` (the model's raw answers, for `--reuse-answers`).",
        "",
    ]
    return "\n".join(lines)
