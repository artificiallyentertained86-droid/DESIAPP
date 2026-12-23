import hashlib

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.auth.deps import current_user
from app.core.errors import AppError
from app.db.session import get_db
from app.foods.mine import visible_to
from app.foods.normalize import normalize
from app.foods.search import search_foods
from app.models.food import Food
from app.models.user import User
from app.schemas.food import CachedFoodOut, FoodListOut, FoodSearchOut, Language, food_out

router = APIRouter(prefix="/foods", tags=["foods"])


@router.get("/search", response_model=FoodSearchOut)
def search(
    q: str = Query(..., min_length=1, max_length=60, description="Food name in any language"),
    lang: Language = Query("en", description="Language for names and portion labels"),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> FoodSearchOut:
    """Find foods by name or alias in English, Urdu or Roman Urdu, best match first.

    "chawal", "چاول" and "rice" all find plain rice. Small spelling mistakes still match.
    """
    if not normalize(q):
        raise AppError("validation_error", "Search text needs at least one letter or digit", 422)
    foods = search_foods(db, q, limit=limit, user=user)
    return FoodSearchOut(query=q, lang=lang, results=[food_out(f, lang) for f in foods])


@router.get(
    "",
    response_model=FoodListOut,
    responses={304: {"description": "Not changed since the version in If-None-Match"}},
)
def all_foods(
    response: Response,
    lang: Language = Query("en"),
    if_none_match: str | None = Header(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """The whole active food table, for the phone's offline cache (DECISIONS D6.9).

    Send the last `ETag` as `If-None-Match`: an unchanged table answers `304` with no body.
    """
    count, latest = db.execute(
        # Every food changed or removed counts: removing one of My foods changes the version.
        select(func.count(), func.max(Food.updated_at)).where(visible_to(user))
    ).one()
    version = hashlib.sha256(f"{count}:{latest}:{lang}".encode()).hexdigest()[:16]
    etag = f'"{version}"'
    if if_none_match == etag:
        return Response(status_code=304, headers={"ETag": etag})
    foods = db.scalars(
        select(Food)
        .where(Food.active.is_(True), visible_to(user))
        .options(selectinload(Food.portions), selectinload(Food.aliases))
        .order_by(Food.category, Food.code)
    )
    response.headers["ETag"] = etag
    return FoodListOut(
        version=version,
        lang=lang,
        foods=[
            CachedFoodOut(
                **food_out(f, lang).model_dump(),
                search_names=sorted({a.alias_norm for a in f.aliases}),
            )
            for f in foods
        ],
    )
