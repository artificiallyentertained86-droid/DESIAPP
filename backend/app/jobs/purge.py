"""Delete what is no longer needed (DECISIONS D7.6).

- Meal photos older than IMAGE_RETENTION_DAYS (section 4: 30 days), unless held for a
  'wrong result' review (90 days at most, D8.12). The scan row and the model's food list stay
  for audits; they hold no photo and no personal details.
- Sign-in codes that expired more than a day ago.
- Refresh tokens that expired more than a day ago. Revoked tokens stay until they expire, so a
  stolen old token is still recognised as reuse (D2.4).

Run once: `python -m app.jobs.purge`. The API also runs it every PURGE_INTERVAL_HOURS.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.core.config import get_settings
from app.models.auth import OtpCode, RefreshToken
from app.models.meal import Scan
from app.vision.store import ImageStore, get_image_store

log = logging.getLogger(__name__)
BATCH = 500


@dataclass
class PurgeResult:
    photos: int = 0
    codes: int = 0
    tokens: int = 0


def purge(session: Session, store: ImageStore) -> PurgeResult:
    now = clock.now()
    result = PurgeResult()
    cutoff = now - timedelta(days=get_settings().image_retention_days)
    while True:
        scans = list(
            session.scalars(
                select(Scan)
                .where(
                    Scan.image_url.is_not(None),
                    Scan.created_at < cutoff,
                    # A photo held for a 'wrong result' review waits for it (D8.12).
                    or_(Scan.keep_until.is_(None), Scan.keep_until < now),
                )
                .limit(BATCH)
                .with_for_update(skip_locked=True)
            )
        )
        if not scans:
            break
        for scan in scans:
            try:
                store.delete(scan.image_url)
            except Exception:  # noqa: BLE001
                log.exception("could not delete photo of scan %s; will retry", scan.id)
                continue
            scan.image_url = None
            result.photos += 1
        session.commit()
        if len(scans) < BATCH:
            break

    day_ago = now - timedelta(days=1)
    result.codes = session.execute(delete(OtpCode).where(OtpCode.expires_at < day_ago)).rowcount
    result.tokens = session.execute(
        delete(RefreshToken).where(RefreshToken.expires_at < day_ago)
    ).rowcount
    session.commit()
    return result


def run_once() -> PurgeResult:
    from sqlalchemy.orm import sessionmaker

    from app.db.session import get_engine

    with sessionmaker(bind=get_engine(), expire_on_commit=False)() as session:
        result = purge(session, get_image_store())
    log.info(
        "purge: %d photos, %d sign-in codes, %d refresh tokens deleted",
        result.photos,
        result.codes,
        result.tokens,
    )
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(run_once())
