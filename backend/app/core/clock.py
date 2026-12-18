"""One place to read the time, so tests can move it forward."""

from datetime import UTC, datetime


def now() -> datetime:
    return datetime.now(UTC)
