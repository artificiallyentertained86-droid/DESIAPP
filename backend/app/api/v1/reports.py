from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.db.session import get_db
from app.models.user import User
from app.reports.service import create_report
from app.schemas.report import ReportIn, ReportOut

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("", status_code=201, response_model=ReportOut)
def report_wrong_result(
    body: ReportIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ReportOut:
    """'Wrong result': share this meal (and its photo) with the review team. Needs consent."""
    report = create_report(db, user, body)
    return ReportOut(id=report.id, status=report.status)
