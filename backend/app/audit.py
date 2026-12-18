"""Audit log (spec section 11, item 7). Never put codes, tokens or health values in `detail`."""

import uuid

from sqlalchemy.orm import Session

from app.models.auth import AuditEvent


def record(
    session: Session, event: str, user_id: uuid.UUID | None, detail: dict | None = None
) -> None:
    session.add(AuditEvent(event=event, user_id=user_id, detail=detail))
