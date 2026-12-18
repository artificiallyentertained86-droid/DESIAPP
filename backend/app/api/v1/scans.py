import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy.orm import Session

from app.auth.deps import current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.scans import service
from app.schemas.meal import MealOut, MealType
from app.schemas.scan import ConfirmIn, ScanOut
from app.vision.client import VisionClient, get_vision_client
from app.vision.runner import ScanRunner, get_scan_runner
from app.vision.store import ImageStore, get_image_store

router = APIRouter(prefix="/scans", tags=["scans"])


@router.post(
    "",
    response_model=ScanOut,
    responses={202: {"model": ScanOut, "description": "Still analysing; poll GET /v1/scans/{id}"}},
)
def create_scan(
    response: Response,
    image: UploadFile = File(..., description="Meal photo: JPEG, PNG or WebP, up to 10 MB"),
    meal_type: MealType = Form(...),
    taken_at: datetime | None = Form(
        None, description="When the photo was taken, for photos queued offline (at most 7 days)"
    ),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    client: VisionClient = Depends(get_vision_client),
    runner: ScanRunner = Depends(get_scan_runner),
    store: ImageStore = Depends(get_image_store),
) -> ScanOut:
    """Upload a meal photo and get a draft list of foods to confirm.

    Answers within about 12 seconds. If the model is slower, the answer is `202` with
    status `pending`: poll `GET /v1/scans/{id}`. Nothing is logged until confirm.
    """
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = image.file.read(limit + 1)
    scan, finished = service.create_scan(
        db,
        user,
        data=data,
        meal_type=meal_type,
        taken_at=taken_at,
        client=client,
        runner=runner,
        store=store,
    )
    if not finished:
        response.status_code = 202
    return scan


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(
    scan_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ScanOut:
    """A scan and its draft items."""
    return service.get_scan(db, user, scan_id)


@router.post("/{scan_id}/confirm", response_model=MealOut)
def confirm_scan(
    scan_id: uuid.UUID,
    body: ConfirmIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> MealOut:
    """Save the user's checked items and get the verdict (section 8).

    Send each draft item's `scan_item_id`. Flagged items the user left unchanged are judged
    on the high end (x1.25) and the result says "estimate".
    """
    return service.confirm_scan(db, user, scan_id, body)
