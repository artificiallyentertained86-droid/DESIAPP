"""M7 hardening: the automated half of the penetration checklist in SECURITY.md.

Each test names the checklist line it covers (for example [API2] or [S11.6]).
"""

import base64
import inspect
import json
import re
import subprocess
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import REPO_ROOT, get_settings
from app.models.auth import AuditEvent, OtpCode, RefreshToken
from app.models.meal import MealLog, Scan
from app.models.user import Profile, Target, User
from tests.conftest import bearer
from tests.test_me import put_profile
from tests.test_scans_api import jpeg, upload

PUBLIC = {
    ("GET", "/v1/health"),
    ("POST", "/v1/auth/otp/request"),
    ("POST", "/v1/auth/otp/verify"),
    ("POST", "/v1/auth/refresh"),
    ("POST", "/v1/auth/logout"),
}
SIGNED_OUT_CODES = {"unauthorized", "not_signed_in", "token_invalid"}
ROTI = [{"food_code": "roti_wheat", "portion_unit": "roti", "portion_count": 2}]


def client_for(test_app, user: User) -> TestClient:
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(user.id))
    return client


def other_user(db_session) -> User:
    other = User(email=f"other-{uuid.uuid4().hex[:6]}@example.com", consent_at=datetime.now(UTC))
    db_session.add(other)
    db_session.flush()
    return other


# ------------------------------------------------------------------ [API2] authentication


def test_every_api_route_needs_sign_in(test_app, anon):
    checked = 0
    for path, operations in test_app.openapi()["paths"].items():
        for method in operations:
            method = method.upper()
            if (method, path) in PUBLIC or not path.startswith("/v1"):
                continue
            url = re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)
            response = anon.request(method, url)
            assert response.status_code == 401, (method, path, response.status_code)
            assert response.json()["error"]["code"] in {
                "unauthorized",
                "not_signed_in",
                "token_invalid",
            }
            checked += 1
    assert checked >= 15


def _token(**claims) -> str:
    base = {
        "sub": str(uuid.uuid4()),
        "type": "access",
        "iss": "desiplate",
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
    }
    return jwt.encode(base | claims, get_settings().jwt_secret, algorithm="HS256")


def test_forged_and_expired_tokens_are_refused(api, user, anon):
    good = api.headers["Authorization"].removeprefix("Bearer ")
    head, body, signature = good.split(".")
    flipped = signature[:-2] + ("AA" if signature[-2:] != "AA" else "BB")
    unsigned = (
        base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode() + f".{body}."
    )
    wrong_key = jwt.encode(
        jwt.decode(good, options={"verify_signature": False}), "another-key" * 4, "HS256"
    )
    expired = _token(sub=str(user.id), exp=datetime.now(UTC) - timedelta(seconds=1))
    refresh_kind = _token(sub=str(user.id), type="refresh")
    for token in (f"{head}.{body}.{flipped}", unsigned, wrong_key, expired, refresh_kind, "x"):
        response = anon.get("/v1/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401, token


# ------------------------------------------------------------------ [API3] mass assignment


def test_clients_cannot_set_fields_they_do_not_own(api, user, db_session):
    email = user.email
    response = api.put(
        "/v1/me/settings",
        json={"language": "ur", "email": "attacker@example.com", "id": str(uuid.uuid4())},
    )
    assert response.status_code in {200, 422}
    db_session.refresh(user)
    assert user.email == email
    meal = api.post(
        "/v1/meals/manual",
        json={
            "meal_type": "lunch",
            "items": ROTI,
            "user_id": str(uuid.uuid4()),
            "verdict": "green",
        },
    )
    if meal.status_code == 200:
        saved = db_session.scalar(select(MealLog).where(MealLog.id == meal.json()["id"]))
        assert saved.user_id == user.id


# ------------------------------------------------------------------ [API4] limits


def test_per_ip_limit_on_code_requests(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "ip_code_requests_per_hour", 3)
    codes = [
        anon.post("/v1/auth/otp/request", json={"email": f"p{i}@example.com"}).status_code
        for i in range(4)
    ]
    assert codes == [204, 204, 204, 429]


def test_per_ip_limit_on_code_checks(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "ip_code_checks_per_10_min", 2)
    body = {"email": "guess@example.com", "code": "000000", "consent": True}
    codes = [anon.post("/v1/auth/otp/verify", json=body).status_code for _ in range(3)]
    assert codes[-1] == 429 and 429 not in codes[:2]


def test_per_ip_limit_on_refresh(anon, monkeypatch):
    monkeypatch.setattr(get_settings(), "ip_refreshes_per_10_min", 2)
    codes = [
        anon.post("/v1/auth/refresh", json={"refresh_token": "x" * 40}).status_code
        for _ in range(3)
    ]
    assert codes[-1] == 429


def test_rate_limiter_window_slides():
    from app.core.security import RateLimiter

    now = [0.0]
    limiter = RateLimiter(now=lambda: now[0])
    assert [limiter.hit("k", 2, 60) for _ in range(3)] == [True, True, False]
    now[0] = 61
    assert limiter.hit("k", 2, 60) is True


# ------------------------------------------------------------------ [API8] configuration


def test_security_headers_and_no_cors(api):
    response = api.get("/v1/me", headers={"Origin": "https://evil.example"})
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert "access-control-allow-origin" not in response.headers
    preflight = api.options(
        "/v1/me",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in preflight.headers


def test_production_answers_only_over_https(test_app, user, monkeypatch):
    monkeypatch.setattr(get_settings(), "app_env", "production")
    plain = TestClient(test_app, base_url="http://api.example", raise_server_exceptions=False)
    refused = plain.get("/v1/me", headers=bearer(user.id))
    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "https_required"
    assert plain.get("/v1/health").status_code == 200  # the load balancer's check
    secure = TestClient(test_app, base_url="https://api.example", raise_server_exceptions=False)
    response = secure.get("/v1/me", headers=bearer(user.id))
    assert response.status_code == 200
    assert response.headers["strict-transport-security"].startswith("max-age=31536000")


def test_unexpected_errors_reveal_nothing(api, monkeypatch):
    from app.targets import service

    def boom(*_):
        raise RuntimeError("database password is hunter2 at /srv/backend/app/secret.py")

    monkeypatch.setattr(service, "me", boom)
    response = api.get("/v1/me")
    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong. Please try again."}
    }
    assert "hunter2" not in response.text and "Traceback" not in response.text


def test_api_docs_are_hidden_in_production(monkeypatch):
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "app_env", "production")
    client = TestClient(create_app(), base_url="https://api.example")
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code in {200, 404}


# ------------------------------------------------------------------ [Q12] duplicate meals


def test_the_same_client_ref_saves_one_meal(api, user, db_session):
    put_profile(api)
    body = {"meal_type": "lunch", "items": ROTI, "client_ref": "1734500000000000-000001-ab"}
    first = api.post("/v1/meals/manual", json=body)
    again = api.post("/v1/meals/manual", json=body)
    assert first.status_code == again.status_code == 200
    assert first.json()["id"] == again.json()["id"]
    count = db_session.scalar(select(func.count()).where(MealLog.user_id == user.id))
    assert count == 1


def test_client_refs_belong_to_one_user(api, test_app, db_session):
    put_profile(api)
    other = client_for(test_app, other_user(db_session))
    put_profile(other)
    body = {"meal_type": "lunch", "items": ROTI, "client_ref": "same-ref"}
    assert (
        api.post("/v1/meals/manual", json=body).json()["id"]
        != (other.post("/v1/meals/manual", json=body).json()["id"])
    )


def test_preview_with_a_client_ref_saves_nothing(api, user, db_session):
    put_profile(api)
    body = {"meal_type": "lunch", "items": ROTI, "client_ref": "preview", "save": False}
    api.post("/v1/meals/manual", json=body)
    assert db_session.scalar(select(func.count()).where(MealLog.user_id == user.id)) == 0


@pytest.mark.parametrize("ref", ["has space", "x" * 65, "semi;colon"])
def test_client_ref_shape_is_checked(api, ref):
    put_profile(api)
    response = api.post(
        "/v1/meals/manual", json={"meal_type": "lunch", "items": ROTI, "client_ref": ref}
    )
    assert response.status_code == 422


# ------------------------------------------------------------------ [S11.6] export and delete


def test_export_has_my_data_and_no_secrets(api, user, db_session):
    put_profile(api)
    api.post("/v1/meals/manual", json={"meal_type": "lunch", "items": ROTI})
    upload(api)
    response = api.get("/v1/me/export")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    data = response.json()
    assert data["format"] == "desiplate-export-1"
    assert data["account"]["email"] == user.email
    assert data["me"]["profile"]["weight_kg"] == 80
    assert len(data["meals"]) == 1 and data["meals"][0]["items"][0]["food_code"] == "roti_wheat"
    assert len(data["scans"]) == 1 and data["scans"][0]["photo_kept"] is True
    text = response.text.lower()
    for secret in ("token_hash", "code_hash", "refresh", "image_url", "local://", "raw_model"):
        assert secret not in text
    events = db_session.scalars(select(AuditEvent).where(AuditEvent.event == "data_exported"))
    assert [e.user_id for e in events] == [user.id]


def test_delete_account_removes_everything(api, test_app, user, db_session, image_store):
    put_profile(api)
    api.post("/v1/meals/manual", json={"meal_type": "lunch", "items": ROTI})
    scan = upload(api).json()
    stored = db_session.scalar(select(Scan.image_url).where(Scan.id == scan["id"]))
    db_session.add(
        OtpCode(
            contact=user.email,
            code_hash="x" * 64,
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
    )
    other = client_for(test_app, other_user(db_session))
    put_profile(other)
    other.post("/v1/meals/manual", json={"meal_type": "dinner", "items": ROTI})
    user_id = user.id

    response = api.delete("/v1/me")
    assert response.status_code == 204

    db_session.expire_all()
    assert db_session.get(User, user_id) is None
    for model in (Profile, Target, MealLog, Scan, RefreshToken):
        assert db_session.scalar(select(func.count()).where(model.user_id == user_id)) == 0
    assert db_session.scalar(select(func.count()).where(OtpCode.contact == user.email)) == 0
    with pytest.raises(FileNotFoundError):
        image_store.load(stored)
    (event,) = db_session.scalars(select(AuditEvent).where(AuditEvent.event == "account_deleted"))
    assert event.user_id is None and event.detail == {"meals": 1, "scans": 1, "photos": 1}
    assert api.get("/v1/me").status_code == 401  # the old token opens nothing
    assert other.get("/v1/meals").json()["meals"]  # other people keep their data


# ------------------------------------------------------------------ [S11.1] photos at rest


def test_photos_are_encrypted_at_rest(api, db_session, image_store):
    put_profile(api)
    scan = upload(api).json()
    url = db_session.scalar(select(Scan.image_url).where(Scan.id == scan["id"]))
    raw = image_store.inner.load(url)
    assert raw.startswith(b"DPE1") and b"\xff\xd8\xff" not in raw[:64]  # not a readable JPEG
    assert image_store.load(url).startswith(b"\xff\xd8")  # the app can still read it


def test_tampered_or_swapped_photos_do_not_decrypt(image_store):
    from cryptography.exceptions import InvalidTag

    a = image_store.save("u/a.jpg", jpeg())
    b = image_store.save("u/b.jpg", jpeg(color=(1, 2, 3)))
    raw = bytearray(image_store.inner.load(a))
    raw[-1] ^= 1
    image_store.inner.save("u/a.jpg", bytes(raw))
    with pytest.raises(InvalidTag):
        image_store.load(a)
    image_store.inner.save("u/a.jpg", image_store.inner.load(b))  # b's file under a's name
    with pytest.raises(InvalidTag):
        image_store.load(a)


def test_photos_saved_before_encryption_can_still_be_read(image_store):
    url = image_store.inner.save("old/photo.jpg", jpeg())
    assert image_store.load(url) == jpeg()


def test_s3_store_keeps_photos_private_and_encrypted():
    from app.vision.store import EncryptedImageStore, S3ImageStore

    class FakeS3:
        def __init__(self):
            self.objects, self.calls = {}, []

        def put_object(self, **kw):
            self.calls.append(kw)
            self.objects[kw["Key"]] = kw["Body"]

        def get_object(self, Bucket, Key):  # noqa: N803
            import io

            return {"Body": io.BytesIO(self.objects[Key])}

        def delete_object(self, Bucket, Key):  # noqa: N803
            del self.objects[Key]

    s3 = FakeS3()
    store = EncryptedImageStore(S3ImageStore(s3, "meals"), b"k" * 32)
    url = store.save("user/scan.jpg", b"photo bytes")
    assert url == "s3://meals/user/scan.jpg"
    assert "ACL" not in s3.calls[0]  # never public
    assert s3.objects["user/scan.jpg"].startswith(b"DPE1")
    assert store.load(url) == b"photo bytes"
    store.delete(url)
    assert s3.objects == {}
    with pytest.raises(ValueError):
        store.save("../escape.jpg", b"x")


# ------------------------------------------------------------------ [S4] retention


def test_purge_deletes_old_photos_codes_and_tokens(api, user, db_session, image_store):
    from app.jobs.purge import purge

    put_profile(api)
    old, recent = upload(api).json(), upload(api).json()
    long_ago = datetime.now(UTC) - timedelta(days=31)
    old_scan = db_session.get(Scan, uuid.UUID(old["id"]))
    old_scan.created_at = long_ago
    old_url = old_scan.image_url
    yesterday = datetime.now(UTC) - timedelta(days=2)
    db_session.add_all(
        [
            OtpCode(contact="a@example.com", code_hash="a" * 64, expires_at=yesterday),
            RefreshToken(user_id=user.id, token_hash="e" * 64, expires_at=yesterday),
            # Revoked but not expired: kept, so reuse of a stolen token is still noticed.
            RefreshToken(
                user_id=user.id,
                token_hash="r" * 64,
                expires_at=datetime.now(UTC) + timedelta(days=20),
                revoked_at=datetime.now(UTC),
            ),
        ]
    )
    db_session.commit()

    result = purge(db_session, image_store)

    assert (result.photos, result.codes, result.tokens) == (1, 1, 1)
    db_session.expire_all()
    assert db_session.get(Scan, uuid.UUID(old["id"])).image_url is None
    assert db_session.get(Scan, uuid.UUID(old["id"])).raw_model_json is not None  # audit
    with pytest.raises(FileNotFoundError):
        image_store.load(old_url)
    assert db_session.get(Scan, uuid.UUID(recent["id"])).image_url is not None
    hashes = set(db_session.scalars(select(RefreshToken.token_hash)))
    assert "r" * 64 in hashes and "e" * 64 not in hashes


# ------------------------------------------------------------------ [S11.5] [S11.7] privacy


def test_the_vision_model_gets_no_personal_data():
    from app.vision.client import VisionClient

    params = list(inspect.signature(VisionClient.analyze).parameters)
    assert params == ["self", "image_jpeg", "foods"]  # no user, profile or email


def test_clinician_target_audit_keeps_no_health_values(api, db_session):
    put_profile(api)
    api.put("/v1/me/targets", json={"carbs_g_day": 150})
    (event,) = db_session.scalars(
        select(AuditEvent).where(AuditEvent.event == "clinician_targets_changed")
    )
    assert event.detail == {"set": ["carbs_g_day"], "cleared": []}
    assert "150" not in json.dumps(event.detail)


# ------------------------------------------------------------------ [S11.3] secrets


SECRET_PATTERNS = [
    r"sk-ant-[A-Za-z0-9_-]{20,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"AKIA[0-9A-Z]{16}",
    r"scrypt\.\d+\.\d+\.\d+\.[A-Za-z0-9+/=]{20,}\.[A-Za-z0-9+/=]{40,}",
    r"ghp_[A-Za-z0-9]{36}",
]


def _repo_files() -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.split()
        return [REPO_ROOT / f for f in out]
    except (OSError, subprocess.CalledProcessError):
        skip = {
            ".git",
            "node_modules",
            "var",
            "__pycache__",
            ".pytest_cache",
            "build",
            ".dart_tool",
        }
        return [
            p
            for p in REPO_ROOT.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(REPO_ROOT).parts)
        ]


def test_no_secrets_in_the_repository():
    found = []
    for path in _repo_files():
        if path.suffix in {".png", ".jpg", ".zip", ".pyc"} or path.name == ".env":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        found += [f"{path.name}: {p}" for p in SECRET_PATTERNS if re.search(p, text)]
    assert found == []


def test_env_file_is_ignored_by_git():
    gitignore = REPO_ROOT / ".gitignore"
    if not gitignore.exists():
        pytest.skip(".gitignore is not in this copy (the Docker test image)")
    ignored = gitignore.read_text().splitlines()
    assert ".env" in ignored
