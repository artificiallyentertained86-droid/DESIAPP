"""One-time sign-in codes: request and verify (DECISIONS D2.3, D2.6)."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.audit import record
from app.auth.codes import CodeSender
from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError
from app.models.auth import OtpCode
from app.models.user import User


def invited(email: str) -> bool:
    """The pilot's invite list (D8.15): emails or @domains; empty means anyone may join."""
    entries = [e.strip().lower() for e in get_settings().signup_allowlist.split(",") if e.strip()]
    if not entries:
        return True
    email = email.lower()
    domain = "@" + email.rpartition("@")[2]
    return email in entries or domain in entries


@dataclass(frozen=True)
class Contact:
    """A normalised contact. Only email is enabled for now (D2.1)."""

    email: str


def contact_from(email: str | None, phone: str | None) -> Contact:
    if bool(email) == bool(phone):
        raise AppError("validation_error", "Send either an email or a phone number", 422)
    if phone:
        raise AppError(
            "sms_not_enabled", "Codes by SMS are not available yet. Use your email.", 400
        )
    try:
        normalised = validate_email(email.strip(), check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise AppError("invalid_email", "This email address does not look right", 422) from exc
    return Contact(email=normalised.lower())


def _hash(contact: str, code: str) -> str:
    key = get_settings().jwt_secret.encode()
    return hmac.new(key, f"{contact}:{code}".encode(), hashlib.sha256).hexdigest()


def request_code(session: Session, contact: Contact, sender: CodeSender) -> None:
    s = get_settings()
    now = clock.now()
    recent = session.execute(
        select(func.count(), func.max(OtpCode.created_at)).where(
            OtpCode.contact == contact.email, OtpCode.created_at > now - timedelta(hours=1)
        )
    ).one()
    count, latest = recent
    if latest is not None and latest > now - timedelta(seconds=s.otp_cooldown_seconds):
        raise AppError("rate_limited", "Please wait a minute before asking for a new code.", 429)
    if count >= s.otp_max_per_hour:
        raise AppError("rate_limited", "Too many codes asked for. Try again in an hour.", 429)

    # Only the newest code works.
    session.execute(
        update(OtpCode)
        .where(OtpCode.contact == contact.email, OtpCode.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    session.add(
        OtpCode(
            contact=contact.email,
            code_hash=_hash(contact.email, code),
            expires_at=now + timedelta(minutes=s.otp_ttl_minutes),
            created_at=now,
        )
    )
    session.commit()
    sender.send(contact.email, code, s.otp_ttl_minutes)


def verify_code(
    session: Session, contact: Contact, code: str, *, consent: bool, language: str | None
) -> tuple[User, bool]:
    """Check the code; sign in or create the user. Returns (user, is_new_user)."""
    s = get_settings()
    now = clock.now()
    wrong = AppError("code_invalid", "The code is wrong or has expired.", 400)

    otp = session.scalar(
        select(OtpCode)
        .where(OtpCode.contact == contact.email, OtpCode.consumed_at.is_(None))
        .order_by(OtpCode.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    if otp is None or otp.expires_at <= now or otp.attempts >= s.otp_max_attempts:
        raise wrong
    if not hmac.compare_digest(otp.code_hash, _hash(contact.email, code.strip())):
        otp.attempts += 1
        session.commit()
        raise wrong

    user = session.scalar(select(User).where(User.email == contact.email))
    is_new = user is None
    if is_new and not invited(contact.email):
        # Checked after the code, so only the email's owner learns it is not on the list.
        raise AppError(
            "not_invited", "DesiPlate is in a closed pilot. Ask your clinic for an invitation.", 403
        )
    if is_new and not consent:
        # The code stays valid so the app can resend it with consent.
        raise AppError("consent_required", "Please accept the privacy notice to continue.", 400)

    otp.consumed_at = now
    if is_new:
        user = User(email=contact.email, language=language or "en", consent_at=now)
        session.add(user)
        session.flush()
    record(session, "sign_in", user.id, {"new_user": is_new, "method": "email_code"})
    return user, is_new
