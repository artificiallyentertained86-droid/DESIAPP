from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.tokens import decode_access_token, unauthorized
from app.db.session import get_db
from app.models.user import User

_bearer = HTTPBearer(auto_error=False, description="Access token from /v1/auth/otp/verify")


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Every route except sign-in and health needs this (spec section 8)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized("unauthorized", "Sign in required.")
    user = db.get(User, decode_access_token(credentials.credentials))
    if user is None:
        raise unauthorized("token_invalid", "Sign in again.")
    return user
