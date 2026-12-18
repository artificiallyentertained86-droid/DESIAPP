"""Test setup: point the app at TEST_DATABASE_URL before anything imports settings."""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://desiplate:desiplate@localhost:5432/desiplate_test",
)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["APP_ENV"] = "test"

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db, get_engine  # noqa: E402

get_settings.cache_clear()
get_engine.cache_clear()

BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["database_url"] = TEST_DATABASE_URL
    return cfg


@pytest.fixture
def client() -> TestClient:
    from app.main import create_app

    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture(scope="module")
def seeded_engine() -> Iterator[Engine]:
    """Test database at the latest migration, with the real seed CSV imported and committed."""
    from app.foods.seed import import_foods, load_units, parse_foods

    command.upgrade(alembic_config(), "head")
    engine = create_engine(TEST_DATABASE_URL)
    units = load_units()
    with Session(engine) as session:
        import_foods(session, parse_foods(units=units), units)
        session.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(seeded_engine: Engine) -> Iterator[Session]:
    """A session whose changes are rolled back after the test, even if the code commits."""
    connection = seeded_engine.connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


class FakeSender:
    """Records sign-in codes instead of emailing them."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, contact: str, code: str, ttl_minutes: int) -> None:
        self.sent.append((contact, code))

    def last_code(self) -> str:
        return self.sent[-1][1]


class FakeClock:
    """A clock tests can move: `clock.advance(minutes=11)`."""

    def __init__(self) -> None:
        self.current = datetime.now(UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, **delta) -> None:
        self.current += timedelta(**delta)


@pytest.fixture
def sender() -> FakeSender:
    return FakeSender()


@pytest.fixture
def clock(monkeypatch) -> FakeClock:
    from app.core import clock as clock_module

    fake = FakeClock()
    monkeypatch.setattr(clock_module, "now", fake.now)
    return fake


LUNCH_REPLY = {
    "not_food": False,
    "items": [
        {"food_id": "roti_wheat", "detected_name": "roti", "portion_unit": "roti",
         "portion_count": 2, "grams_estimate": 80, "confidence": 0.92, "size_confidence": "medium"},
        {"food_id": "chicken_karahi", "detected_name": "karahi", "portion_unit": "katori",
         "portion_count": 1, "grams_estimate": 180, "fat_level": "high", "confidence": 0.5,
         "size_confidence": "medium"},
    ],
    "notes": "Two rotis and a curry.",
}  # fmt: skip


class ScriptedVision:
    """A vision client that answers from a script: dicts, bad text, or exceptions to raise.
    With an empty script it answers LUNCH_REPLY (karahi has low confidence)."""

    def __init__(self) -> None:
        self.script: list = []
        self.calls = 0

    def analyze(self, image_jpeg, foods):
        from app.vision.client import VisionReply

        self.calls += 1
        reply = self.script.pop(0) if self.script else LUNCH_REPLY
        if isinstance(reply, Exception):
            raise reply
        return VisionReply(raw=reply, model_name="scripted-test")


class InlineRunner:
    """Runs the analysis at once in the test's session."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def run(self, job, wait_seconds) -> bool:
        job(self.session)
        return True


class DeferredRunner(InlineRunner):
    """Holds the analysis back, as if the model were slow; `finish()` runs it."""

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.jobs = []

    def run(self, job, wait_seconds) -> bool:
        self.jobs.append(job)
        return False

    def finish(self) -> None:
        while self.jobs:
            self.jobs.pop(0)(self.session)


@pytest.fixture
def vision() -> ScriptedVision:
    return ScriptedVision()


@pytest.fixture
def runner(db_session: Session) -> InlineRunner:
    return InlineRunner(db_session)


@pytest.fixture
def image_store(tmp_path):
    # The real stack: encrypted photos (D7.4) on local disk.
    import base64

    from app.core.config import get_settings
    from app.vision.store import EncryptedImageStore, LocalImageStore

    key = base64.b64decode(get_settings().image_encryption_key)
    return EncryptedImageStore(LocalImageStore(tmp_path / "images"), key)


@pytest.fixture
def test_app(db_session: Session, sender: FakeSender, vision, runner, image_store):
    """The app, reading and writing through `db_session`, sending codes to `sender`,
    and using the scripted vision model, runner and a temporary photo folder."""
    from app.auth.codes import get_code_sender
    from app.main import create_app
    from app.vision.client import get_vision_client
    from app.vision.runner import get_scan_runner
    from app.vision.store import get_image_store

    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_code_sender] = lambda: sender
    app.dependency_overrides[get_vision_client] = lambda: vision
    app.dependency_overrides[get_scan_runner] = lambda: runner
    app.dependency_overrides[get_image_store] = lambda: image_store
    return app


@pytest.fixture
def anon(test_app) -> TestClient:
    """A client that is not signed in."""
    return TestClient(test_app, raise_server_exceptions=False)


@pytest.fixture
def user(db_session: Session):
    from app.models.user import User

    created = User(email=f"user-{uuid.uuid4().hex[:8]}@example.com", consent_at=datetime.now(UTC))
    db_session.add(created)
    db_session.flush()
    return created


def bearer(user_id: uuid.UUID) -> dict[str, str]:
    from app.auth.tokens import create_access_token

    token, _ = create_access_token(user_id)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api(test_app, user) -> TestClient:
    """A client signed in as `user`."""
    client = TestClient(test_app, raise_server_exceptions=False)
    client.headers.update(bearer(user.id))
    return client


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    """Per-IP limits (D7.9) count across requests; every test starts with none."""
    from app.core.security import limiter

    limiter.reset()
    yield
    limiter.reset()
