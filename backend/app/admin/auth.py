"""Admin accounts, passwords and sessions for the dietitian's page (DECISIONS D7.11).

Passwords are hashed with scrypt (Python standard library); accounts come from ADMIN_USERS.
The session is a signed token in an HttpOnly, SameSite=Strict cookie limited to /admin, and it
carries the CSRF token that every form must send back.
"""

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

import jwt

from app.core import clock
from app.core.config import get_settings

COOKIE = "dp_admin"
AUDIENCE = "desiplate-admin"
MIN_PASSWORD = 12
_N, _R, _P = 2**15, 8, 1  # scrypt cost: about 50 ms and 32 MB per check


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD:
        raise ValueError(f"The password needs at least {MIN_PASSWORD} characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=64 * 2**20)
    b64 = base64.b64encode
    # Dots, not $: Docker Compose would read $ in an .env value as a variable.
    return f"scrypt.{_N}.{_R}.{_P}.{b64(salt).decode()}.{b64(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split(".")
        if kind != "scrypt":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            n=int(n),
            r=int(r),
            p=int(p),
            maxmem=64 * 2**20,
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


# Checked when the name is unknown, so a wrong name takes as long as a wrong password.
_DUMMY = hash_password("not-a-real-password-just-for-timing")


def admin_users() -> dict[str, str]:
    users = {}
    for entry in get_settings().admin_entries():
        name, _, hashed = entry.partition(":")
        users[name.strip()] = hashed.strip()
    return users


def check_login(name: str, password: str) -> bool:
    stored = admin_users().get(name)
    ok = verify_password(password, stored or _DUMMY)
    return ok and stored is not None


def _key() -> bytes:
    # Its own key, derived from JWT_SECRET: an app token can never pass as an admin session.
    return hmac.new(get_settings().jwt_secret.encode(), b"desiplate-admin", "sha256").digest()


@dataclass
class AdminSession:
    name: str
    csrf: str


def new_session_token(name: str) -> str:
    s = get_settings()
    now = clock.now()
    claims = {
        "sub": name,
        "aud": AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=s.admin_session_hours)).timestamp()),
        "csrf": secrets.token_urlsafe(24),
    }
    return jwt.encode(claims, _key(), algorithm="HS256")


def read_session(token: str | None) -> AdminSession | None:
    if not token:
        return None
    try:
        claims = jwt.decode(
            token,
            _key(),
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp", "sub", "aud", "csrf"]},
        )
    except jwt.PyJWTError:
        return None
    if claims["sub"] not in admin_users():  # removed from ADMIN_USERS: signed out at once
        return None
    return AdminSession(name=claims["sub"], csrf=claims["csrf"])


def csrf_ok(session: AdminSession, sent: str | None) -> bool:
    return bool(sent) and hmac.compare_digest(session.csrf, sent or "")
