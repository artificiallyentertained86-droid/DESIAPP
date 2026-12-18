"""Email one-time-code sign-in, tokens and protected routes (spec sections 8 and 11)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models.auth import AuditEvent, OtpCode, RefreshToken
from app.models.user import User
from tests.conftest import bearer

EMAIL = "ayesha@example.com"


def sign_in(anon, sender, email=EMAIL, consent=True, **extra):
    assert anon.post("/v1/auth/otp/request", json={"email": email}).status_code == 204
    return anon.post(
        "/v1/auth/otp/verify",
        json={"email": email, "code": sender.last_code(), "consent": consent, **extra},
    )


def test_new_user_signs_in_and_reaches_protected_route(anon, sender, db_session):
    response = sign_in(anon, sender, language="ur")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_new_user"] is True
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["user"]["email"] == EMAIL
    assert body["user"]["language"] == "ur"
    assert body["user"]["consent_at"] is not None

    me = anon.get("/v1/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["eligibility"] == {"eligible": False, "reason": "no_profile", "message": None}

    events = db_session.scalars(select(AuditEvent).where(AuditEvent.event == "sign_in")).all()
    assert events[-1].detail == {"new_user": True, "method": "email_code"}


def test_existing_user_needs_no_consent(anon, sender, db_session):
    user = User(email="old@example.com")
    db_session.add(user)
    db_session.flush()
    response = sign_in(anon, sender, email="old@example.com", consent=False)
    assert response.status_code == 200
    assert response.json()["is_new_user"] is False


def test_new_user_without_consent_is_asked_and_code_stays_valid(anon, sender):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    code = sender.last_code()
    first = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": code})
    assert first.status_code == 400
    assert first.json()["error"]["code"] == "consent_required"
    second = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": code, "consent": True})
    assert second.status_code == 200


def test_email_is_normalised(anon, sender, db_session):
    anon.post("/v1/auth/otp/request", json={"email": "  Ayesha@Example.COM "})
    assert sender.sent[-1][0] == EMAIL
    response = anon.post(
        "/v1/auth/otp/verify",
        json={"email": "AYESHA@example.com", "code": sender.last_code(), "consent": True},
    )
    assert response.status_code == 200
    assert db_session.scalar(select(User).where(User.email == EMAIL)) is not None


def test_codes_are_stored_only_as_hashes(anon, sender, db_session):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    stored = db_session.scalar(select(OtpCode).where(OtpCode.contact == EMAIL))
    assert sender.last_code() not in stored.code_hash
    assert len(stored.code_hash) == 64


def test_wrong_code_five_times_locks_the_code(anon, sender):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    good = sender.last_code()
    bad = "000000" if good != "000000" else "111111"
    for _ in range(5):
        r = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": bad, "consent": True})
        assert r.json()["error"]["code"] == "code_invalid"
    r = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": good, "consent": True})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "code_invalid"


def test_code_expires_after_10_minutes(anon, sender, clock):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    clock.advance(minutes=10, seconds=1)
    r = anon.post(
        "/v1/auth/otp/verify", json={"email": EMAIL, "code": sender.last_code(), "consent": True}
    )
    assert r.json()["error"]["code"] == "code_invalid"


def test_code_works_just_before_expiry(anon, sender, clock):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    clock.advance(minutes=9, seconds=59)
    r = anon.post(
        "/v1/auth/otp/verify", json={"email": EMAIL, "code": sender.last_code(), "consent": True}
    )
    assert r.status_code == 200


def test_only_the_newest_code_works(anon, sender, clock):
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    first = sender.last_code()
    clock.advance(seconds=61)
    anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    second = sender.last_code()
    if first != second:
        r = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": first, "consent": True})
        assert r.json()["error"]["code"] == "code_invalid"
    r = anon.post("/v1/auth/otp/verify", json={"email": EMAIL, "code": second, "consent": True})
    assert r.status_code == 200


def test_code_requests_are_rate_limited(anon, sender, clock):
    assert anon.post("/v1/auth/otp/request", json={"email": EMAIL}).status_code == 204
    too_soon = anon.post("/v1/auth/otp/request", json={"email": EMAIL})
    assert too_soon.status_code == 429
    assert too_soon.json()["error"]["code"] == "rate_limited"

    for _ in range(4):  # 5 in an hour are allowed
        clock.advance(seconds=61)
        assert anon.post("/v1/auth/otp/request", json={"email": EMAIL}).status_code == 204
    clock.advance(seconds=61)
    assert anon.post("/v1/auth/otp/request", json={"email": EMAIL}).status_code == 429
    clock.advance(hours=1)
    assert anon.post("/v1/auth/otp/request", json={"email": EMAIL}).status_code == 204


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({"phone": "+923001234567"}, 400, "sms_not_enabled"),
        ({"email": EMAIL, "phone": "+923001234567"}, 422, "validation_error"),
        ({}, 422, "validation_error"),
        ({"email": "not-an-email"}, 422, "invalid_email"),
    ],
)
def test_bad_contacts(anon, body, status, code):
    response = anon.post("/v1/auth/otp/request", json=body)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_refresh_rotates_and_reuse_revokes_everything(anon, sender, db_session):
    tokens = sign_in(anon, sender).json()
    first_refresh = tokens["refresh_token"]

    rotated = anon.post("/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert rotated.status_code == 200
    second_refresh = rotated.json()["refresh_token"]
    assert second_refresh != first_refresh
    assert anon.get("/v1/me", headers={"Authorization": f"Bearer {rotated.json()['access_token']}"})

    # The replaced token is used again: treat as stolen and revoke all.
    reused = anon.post("/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert reused.status_code == 401
    assert anon.post("/v1/auth/refresh", json={"refresh_token": second_refresh}).status_code == 401
    assert (
        db_session.scalar(select(AuditEvent).where(AuditEvent.event == "refresh_token_reuse"))
        is not None
    )


def test_refresh_token_expires_after_30_days(anon, sender, clock):
    tokens = sign_in(anon, sender).json()
    clock.advance(days=30, seconds=1)
    r = anon.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "token_expired"


def test_refresh_tokens_are_stored_hashed(anon, sender, db_session):
    tokens = sign_in(anon, sender).json()
    hashes = db_session.scalars(select(RefreshToken.token_hash)).all()
    assert tokens["refresh_token"] not in hashes


def test_logout_revokes_the_refresh_token(anon, sender):
    tokens = sign_in(anon, sender).json()
    assert (
        anon.post("/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code
        == 204
    )
    r = anon.post("/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 401


@pytest.mark.parametrize("path", ["/v1/me", "/v1/foods/search?q=roti"])
def test_protected_routes_need_a_token(anon, path):
    response = anon.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_bad_and_expired_access_tokens(anon, user, clock):
    garbage = anon.get("/v1/me", headers={"Authorization": "Bearer not.a.token"})
    assert garbage.json()["error"]["code"] == "token_invalid"

    clock.advance(minutes=-16)  # token issued 16 minutes ago, valid for 15
    expired = bearer(user.id)
    clock.advance(minutes=16)
    response = anon.get("/v1/me", headers=expired)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


def test_refresh_token_cannot_be_used_as_access_token(anon, sender):
    tokens = sign_in(anon, sender).json()
    r = anon.get("/v1/me", headers={"Authorization": f"Bearer {tokens['refresh_token']}"})
    assert r.json()["error"]["code"] == "token_invalid"


def test_token_signed_with_another_secret_is_rejected(anon, user, monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "jwt_secret", "some-other-secret-value-that-is-long-enough")
    forged = bearer(user.id)
    monkeypatch.undo()
    assert anon.get("/v1/me", headers=forged).json()["error"]["code"] == "token_invalid"


def test_health_stays_open(anon):
    assert anon.get("/v1/health").status_code == 200


def test_smtp_sender_builds_a_bilingual_email(monkeypatch):
    from app.auth import codes
    from app.core.config import Settings

    sent = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent["server"] = (host, port)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            sent["tls"] = True

        def login(self, user, password):
            sent["login"] = user

        def send_message(self, msg):
            sent["msg"] = msg

    monkeypatch.setattr(codes.smtplib, "SMTP", FakeSMTP)
    settings = Settings(
        otp_delivery="smtp", smtp_host="smtp.example.com", smtp_from="no-reply@example.com",
        smtp_user="mailer", smtp_password="pw",
    )  # fmt: skip
    codes.SmtpEmailSender(settings).send(EMAIL, "123456", 10)
    assert sent["server"] == ("smtp.example.com", 587)
    assert sent["tls"] is True
    body = sent["msg"].get_content()
    assert "123456" in body and "کوڈ" in body
    assert sent["msg"]["To"] == EMAIL


def test_code_expiry_setting_is_10_minutes():
    from app.core.config import get_settings

    assert timedelta(minutes=get_settings().otp_ttl_minutes) == timedelta(minutes=10)
