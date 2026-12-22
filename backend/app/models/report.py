"""'Wrong result' reports from the pilot (spec section 12; DECISIONS D8.11 to D8.13)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import sql_in
from app.db.base import Base, IdTimestampMixin

REPORT_REASONS = ("wrong_food", "wrong_amount", "wrong_verdict", "other")
REPORT_STATUSES = ("open", "reviewed")


class ResultReport(IdTimestampMixin, Base):
    __tablename__ = "result_reports"
    __table_args__ = (
        CheckConstraint(sql_in("reason", REPORT_REASONS), name="ck_result_reports_reason"),
        CheckConstraint(sql_in("status", REPORT_STATUSES), name="ck_result_reports_status"),
    )

    # Deleting the account deletes its reports (D8.12).
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scans.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    # What the user saw, recomputed by the server: items, totals, verdict, rules version,
    # and the model's draft when there was a photo (D8.11).
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open", index=True)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[str | None] = mapped_column(String(80))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
