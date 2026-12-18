"""Access tokens (signed JWT, 15 minutes) and refresh tokens (random, hashed, rotated)."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.audit import record
from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.auth import RefreshToken
from app.models.user import User

ISSUER = "desiplate"
ALGORITHM = "HS256"


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int  # seconds until the access token expires


def unauthorized(code: str, message: str) -> AppError:
    return AppError(code, message, status_code=401, headers={"WWW-Authenticate": "Bearer"})


def create_access_token(user_id: uuid.UUID) -> tuple[str, int]:
    settings = get_settings()
    issued = clock.now()
    lifetime = timedelta(minutes=settings.access_token_minutes)
    claims = {
        "sub": str(user_id),
        "type": "access",
        "iss": ISSUER,
        "iat": issued,
        "exp": issued + lifetime,
    }
    token = jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)
    return token, int(lifetime.total_seconds())


def decode_access_token(token: str) -> uuid.UUID:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["sub", "exp", "iat", "iss", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise unauthorized("token_expired", "Session expired. Refresh the token.") from exc
    except jwt.PyJWTError as exc:
        raise unauthorized("token_invalid", "Sign in again.") from exc
    if claims.get("type") != "access":
        raise unauthorized("token_invalid", "Sign in again.")
    try:
        return uuid.UUID(claims["sub"])
    except ValueError as exc:
        raise unauthorized("token_invalid", "Sign in again.") from exc


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_tokens(session: Session, user: User) -> TokenPair:
    raw = secrets.token_urlsafe(48)
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=_hash(raw),
            expires_at=clock.now() + timedelta(days=get_settings().refresh_token_days),
        )
    )
    access, expires_in = create_access_token(user.id)
    return TokenPair(access_token=access, refresh_token=raw, expires_in=expires_in)


def rotate_refresh_token(session: Session, raw: str) -> tuple[User, TokenPair]:
    """Swap a refresh token for a new pair. Reusing a replaced token revokes all of them."""
    stored = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw)))
    now = clock.now()
    if stored is None:
        raise unauthorized("token_invalid", "Sign in again.")
    if stored.revoked_at is not None:
        revoke_all(session, stored.user_id)
        record(session, "refresh_token_reuse", stored.user_id)
        session.commit()
        raise unauthorized("token_invalid", "Sign in again.")
    if stored.expires_at <= now:
        raise unauthorized("token_expired", "Sign in again.")
    user = session.get(User, stored.user_id)
    if user is None:
        raise unauthorized("token_invalid", "Sign in again.")
    stored.revoked_at = now
    pair = issue_tokens(session, user)
    session.commit()
    return user, pair


def revoke_refresh_token(session: Session, raw: str) -> None:
    stored = session.scalar(select(RefreshToken).where(RefreshToken.token_hash == _hash(raw)))
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = clock.now()
        session.commit()


def revoke_all(session: Session, user_id: uuid.UUID) -> None:
    session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )
