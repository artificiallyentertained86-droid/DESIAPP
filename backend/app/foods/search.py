"""Food search across names and aliases in English, Roman Urdu and Urdu (DECISIONS D1.12)."""

from sqlalchemy import Float, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session, selectinload

from app.foods.mine import shared_only, visible_to
from app.foods.normalize import normalize
from app.models.food import Food, FoodAlias

# Scores for how a stored name matches the query; the best name of each food counts.
EXACT, PREFIX, WORD_PREFIX, CONTAINS, FUZZY_WEIGHT = 1.0, 0.85, 0.8, 0.7, 0.65
FUZZY_THRESHOLD = 0.3  # pg_trgm similarity needed for a typo match
FALLBACK_PENALTY = 0.5  # "unknown curry" rows rank below real foods
LENGTH_PENALTY = 0.002  # per character of the matched name


def search_foods(session: Session, query: str, limit: int = 20, user=None) -> list[Food]:
    """Shared foods, plus the user's own foods when a user is given (D9.1)."""
    q = normalize(query)
    if not q:
        return []

    name = FoodAlias.alias_norm
    fuzzy = func.greatest(func.similarity(name, q), func.word_similarity(q, name))
    score = case(
        (name == q, literal(EXACT)),
        (name.startswith(q, autoescape=True), literal(PREFIX)),
        (name.contains(" " + q, autoescape=True), literal(WORD_PREFIX)),
        (name.contains(q, autoescape=True), literal(CONTAINS)),
        else_=cast(fuzzy, Float) * FUZZY_WEIGHT,
    )
    # Among equal matches a shorter name is closer: "chicken curry" before
    # "potato cauliflower curry".
    score = score - func.length(name) * LENGTH_PENALTY
    best = (
        select(FoodAlias.food_id, func.max(score).label("score"))
        .where(or_(name.contains(q, autoescape=True), fuzzy >= FUZZY_THRESHOLD))
        .group_by(FoodAlias.food_id)
        .subquery()
    )
    ranked = best.c.score * case((Food.is_fallback, FALLBACK_PENALTY), else_=1.0)
    stmt = (
        select(Food)
        .join(best, best.c.food_id == Food.id)
        .where(Food.active.is_(True), shared_only() if user is None else visible_to(user))
        .options(selectinload(Food.portions))
        .order_by(ranked.desc(), Food.name_en)
        .limit(limit)
    )
    return list(session.scalars(stmt))
