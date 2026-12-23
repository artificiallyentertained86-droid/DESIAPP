"""The dietitian's food-table page at /admin (DECISIONS D7.11 to D7.13).

Server-rendered HTML: no JavaScript, auto-escaped templates, strict Content-Security-Policy.
"""

import csv
import io
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.admin.auth import (
    COOKIE,
    AdminSession,
    admin_users,
    check_login,
    csrf_ok,
    new_session_token,
    read_session,
)
from app.audit import record
from app.core import clock
from app.core.config import get_settings
from app.core.constants import FOOD_CATEGORIES
from app.core.errors import AppError
from app.core.security import client_ip, limiter
from app.db.session import get_db
from app.foods.mine import shared_only
from app.foods.normalize import normalize
from app.foods.seed import REQUIRED_COLUMNS, apply_spec, food_row, load_units, parse_row
from app.models.auth import AuditEvent
from app.models.food import Food, FoodAlias

HERE = Path(__file__).parent
templates = Jinja2Templates(directory=HERE / "templates")  # autoescape on for .html
templates.env.filters["num"] = lambda v: "" if v is None else f"{float(v):g}"  # 38.00 -> 38

router = APIRouter(prefix="/admin", include_in_schema=False)

FAILURE_WINDOW = 15 * 60
TEXT_FIELDS = ("name_en", "name_roman", "name_ur", "data_source", "notes", "portions", "gi")
NUMBER_FIELDS = (
    "kcal_100g",
    "carbs_100g",
    "sugar_100g",
    "fiber_100g",
    "protein_100g",
    "fat_100g",
    "sodium_mg_100g",
)
FLAGS = ("verified", "fat_adjustable", "is_fallback")


def admin_enabled() -> None:
    """Without ADMIN_USERS the page does not exist (404)."""
    if not admin_users():
        raise AppError("not_found", "Not found", 404)


router.dependencies.append(Depends(admin_enabled))


def _session(request: Request) -> AdminSession | None:
    return read_session(request.cookies.get(COOKIE))


def _to_login() -> RedirectResponse:
    return RedirectResponse("/admin/login", status_code=303)


def _page(request: Request, template: str, status: int = 200, **context) -> HTMLResponse:
    return templates.TemplateResponse(request, template, context, status_code=status)


def _forbidden(request: Request) -> HTMLResponse:
    return HTMLResponse("Form expired. Go back, reload the page and try again.", status_code=403)


# ------------------------------------------------------------------ sign-in


@router.get("/static/admin.css")
def stylesheet() -> FileResponse:
    return FileResponse(HERE / "static" / "admin.css", media_type="text/css")


@router.get("")
def home(request: Request) -> RedirectResponse:
    return RedirectResponse("/admin/foods" if _session(request) else "/admin/login", 303)


@router.get("/login")
def login_page(request: Request) -> Response:
    if _session(request):
        return RedirectResponse("/admin/foods", 303)
    return _page(request, "login.html", admin=None)


@router.post("/login")
def login(
    request: Request,
    name: str = Form("", max_length=80),
    password: str = Form("", max_length=200),
    db: Session = Depends(get_db),
) -> Response:
    s = get_settings()
    name = name.strip()
    refused = "Wrong name or password."
    if not limiter.hit(f"admin_login:{client_ip(request)}", s.admin_sign_ins_per_15_min, 900):
        return _page(
            request,
            "login.html",
            429,
            admin=None,
            name=name,
            error="Too many attempts. Wait 15 minutes.",
        )
    failures = f"admin_fail:{name.lower()}"
    if limiter.count(failures, FAILURE_WINDOW) >= s.admin_lock_after_failures:
        # Locked: not even the right password works until the window passes.
        record(db, "admin_sign_in_failed", None, {"admin": name[:80], "reason": "locked"})
        db.commit()
        return _page(
            request,
            "login.html",
            429,
            admin=None,
            name=name,
            error="This account is locked for 15 minutes after wrong passwords.",
        )
    if not check_login(name, password):
        limiter.hit(failures, 10_000, FAILURE_WINDOW)
        record(db, "admin_sign_in_failed", None, {"admin": name[:80]})
        db.commit()
        return _page(request, "login.html", 401, admin=None, name=name, error=refused)

    limiter.clear(failures)
    record(db, "admin_sign_in", None, {"admin": name})
    db.commit()
    response = RedirectResponse("/admin/foods", status_code=303)
    response.set_cookie(
        COOKIE,
        new_session_token(name),
        max_age=s.admin_session_hours * 3600,
        httponly=True,
        secure=s.app_env == "production",
        samesite="strict",
        path="/admin",
    )
    return response


@router.post("/logout")
def logout(request: Request, csrf: str = Form("")) -> Response:
    session = _session(request)
    if session and not csrf_ok(session, csrf):
        return _forbidden(request)
    response = _to_login()
    response.delete_cookie(COOKIE, path="/admin")
    return response


# ------------------------------------------------------------------ foods


@router.get("/foods")
def food_list(
    request: Request,
    q: str = "",
    verified: str = "",
    category: str = "",
    db: Session = Depends(get_db),
) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    # The food table everyone uses; users' own foods are on the My foods page (D9.3).
    query = (
        select(Food)
        .where(shared_only())
        .order_by(Food.active.desc(), Food.verified, Food.category, Food.name_en)
    )
    if q.strip():
        norm = normalize(q)
        like = f"%{norm}%"
        query = query.where(
            or_(
                Food.code.ilike(f"%{q.strip()}%"),
                Food.id.in_(select(FoodAlias.food_id).where(FoodAlias.alias_norm.like(like))),
            )
        )
    if verified in {"yes", "no"}:
        query = query.where(Food.verified.is_(verified == "yes"))
    if category in FOOD_CATEGORIES:
        query = query.where(Food.category == category)
    foods = list(db.scalars(query.limit(1000)))
    total, verified_count = db.execute(
        select(func.count(), func.count().filter(Food.verified.is_(True))).where(
            Food.active.is_(True), shared_only()
        )
    ).one()
    return _page(
        request,
        "foods.html",
        admin=session,
        foods=foods,
        q=q,
        verified=verified,
        category=category,
        categories=FOOD_CATEGORIES,
        total=total,
        verified_count=verified_count,
        notice=request.query_params.get("saved") and "Saved.",
    )


@router.get("/foods.csv")
def food_csv(request: Request, db: Session = Depends(get_db)) -> Response:
    """The whole table in the seed format (D7.13), to save back to data/foods_seed.csv."""
    if not _session(request):
        return _to_login()
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=REQUIRED_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for food in db.scalars(
        select(Food)
        .where(Food.active.is_(True), shared_only())
        .options(selectinload(Food.aliases), selectinload(Food.portions))
        .order_by(Food.category, Food.code)
    ):
        writer.writerow(food_row(food))
    return Response(
        out.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="foods_seed.csv"'},
    )


def _form_row(form) -> dict[str, str]:
    """The submitted form as CSV cells, so the importer's checks apply unchanged."""
    row = {c: str(form.get(c, "")).strip()[:2000] for c in REQUIRED_COLUMNS}
    for column in ("aliases_en", "aliases_roman", "aliases_ur"):
        lines = str(form.get(column, "")).replace("|", "\n").splitlines()
        row[column] = "|".join(line.strip() for line in lines if line.strip())
    for flag in FLAGS:
        row[flag] = "yes" if form.get(flag) == "yes" else "no"
    return row


def _history(db: Session, code: str) -> list[dict]:
    events = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.event.in_(["food_created", "food_edited"]),
            AuditEvent.detail["food"].astext == code,
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(30)
    )
    out = []
    for e in events:
        detail = e.detail or {}
        if e.event == "food_created":
            what = "added the food"
        else:
            changes = detail.get("changes", {})
            what = "; ".join(f"{k}: {v[0] or '–'} → {v[1] or '–'}" for k, v in changes.items())
        out.append({"when": e.created_at, "who": detail.get("admin", "?"), "what": what})
    return out


def _form_page(request, db, session, row, *, is_new, food=None, problems=None, status=200):
    return _page(
        request,
        "food_form.html",
        status,
        admin=session,
        row=row,
        is_new=is_new,
        active=food.active if food is not None else row.get("active", "yes") == "yes",
        categories=FOOD_CATEGORIES,
        units=sorted(load_units()),
        problems=problems or [],
        verified_by=food.verified_by if food is not None else None,
        verified_at=food.verified_at if food is not None else None,
        history=_history(db, row["code"]) if not is_new else [],
    )


def _load(db: Session, code: str) -> Food | None:
    return db.scalar(
        select(Food)
        .where(Food.code == code, shared_only())
        .options(selectinload(Food.aliases), selectinload(Food.portions))
    )


@router.get("/foods/new")
def new_food_page(request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    row = {c: "" for c in REQUIRED_COLUMNS} | {
        "category": FOOD_CATEGORIES[0],
        "verified": "no",
        "fat_adjustable": "no",
        "is_fallback": "no",
        "data_source": f"Dietitian entry ({session.name})",
    }
    return _form_page(request, db, session, row, is_new=True)


@router.get("/foods/{code}")
def food_page(code: str, request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    food = _load(db, code)
    if food is None:
        raise AppError("not_found", "Food not found", 404)
    return _form_page(request, db, session, food_row(food), is_new=False, food=food)


def _save(request: Request, db: Session, session: AdminSession, form, food: Food | None):
    row = _form_row(form)
    is_new = food is None
    if not is_new:
        row["code"] = food.code  # the code never changes: old meals point at it
    units = load_units()
    spec, problems = parse_row(row, units)

    # Names must stay unique across foods, as in the CSV import.
    norms = {normalize(text) for text, _ in spec.aliases if normalize(text)}
    clash = db.execute(
        select(FoodAlias.alias, Food.code)
        .join(Food)
        .where(
            FoodAlias.alias_norm.in_(norms),
            Food.code != row["code"],
            Food.active.is_(True),
            shared_only(),
        )
    ).first()
    if clash:
        problems.append(f"the name '{clash.alias}' is already used by {clash.code}")
    if is_new and _load(db, row["code"]) is not None:
        problems.append(f"code {row['code']} is already used")
    if spec.is_fallback:
        other = db.scalar(
            select(Food.code).where(
                Food.category == spec.category,
                Food.is_fallback.is_(True),
                Food.code != row["code"],
                Food.active.is_(True),
                shared_only(),
            )
        )
        if other:
            problems.append(f"{other} is already the fallback for {spec.category}")
    if (
        food is not None
        and food.is_fallback
        and (not spec.is_fallback or form.get("active") != "yes" or spec.category != food.category)
    ):
        # Unrecognised foods are logged as their category's fallback (D4.x): keep one.
        problems.append(
            f"this is the fallback for {food.category}: make another food the fallback first"
        )
    if problems:
        row["active"] = "yes" if form.get("active") == "yes" else "no"
        return _form_page(
            request, db, session, row, is_new=is_new, food=food, problems=problems, status=400
        )

    before = food_row(food) | {"active": "yes" if food.active else "no"} if food else {}
    if is_new:
        food = Food(code=row["code"])
        db.add(food)
    was_verified = food.verified
    apply_spec(db, food, spec, units)
    food.active = form.get("active") == "yes"
    food.edited_in_admin = True
    now = clock.now()
    food.updated_at = now  # the app's food cache and search see the change at once (D7.12)
    if spec.verified and not was_verified:
        food.verified_by, food.verified_at = session.name, now
    elif not spec.verified:
        food.verified_by = food.verified_at = None

    after = row | {"active": "yes" if food.active else "no"}
    if is_new:
        record(db, "food_created", None, {"admin": session.name, "food": food.code})
    else:
        changes = {k: [before.get(k, ""), v] for k, v in after.items() if before.get(k, "") != v}
        if changes:
            record(
                db,
                "food_edited",
                None,
                {"admin": session.name, "food": food.code, "changes": changes},
            )
    db.commit()
    return RedirectResponse(f"/admin/foods?saved=1&q={quote(food.code)}", status_code=303)


@router.post("/foods/new")
async def create_food(request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    form = await request.form()
    if not csrf_ok(session, form.get("csrf")):
        return _forbidden(request)
    return _save(request, db, session, form, None)


@router.post("/foods/{code}")
async def edit_food(code: str, request: Request, db: Session = Depends(get_db)) -> Response:
    session = _session(request)
    if not session:
        return _to_login()
    form = await request.form()
    if not csrf_ok(session, form.get("csrf")):
        return _forbidden(request)
    food = _load(db, code)
    if food is None:
        raise AppError("not_found", "Food not found", 404)
    return _save(request, db, session, form, food)
