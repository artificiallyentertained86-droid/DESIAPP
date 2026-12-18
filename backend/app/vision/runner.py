"""Runs a scan analysis, waiting up to a limit before the API answers 202 (D4.8)."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import lru_cache
from typing import Protocol

from sqlalchemy.orm import Session

from app.db.session import get_engine

logger = logging.getLogger("desiplate.vision")
Job = Callable[[Session], None]


class ScanRunner(Protocol):
    def run(self, job: Job, wait_seconds: float) -> bool:
        """Start the job; return True if it finished within wait_seconds."""
        ...


def _run_with_own_session(job: Job) -> None:
    try:
        with Session(get_engine(), expire_on_commit=False) as session:
            job(session)
            session.commit()
    except Exception:  # the job records its own failures; this is a last guard
        logger.exception("Scan analysis crashed")


class ThreadRunner:
    def __init__(self, workers: int = 4) -> None:
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="scan")

    def run(self, job: Job, wait_seconds: float) -> bool:
        future = self.pool.submit(_run_with_own_session, job)
        try:
            future.result(timeout=wait_seconds)
            return True
        except FutureTimeout:
            return False


@lru_cache
def get_scan_runner() -> ScanRunner:
    return ThreadRunner()
