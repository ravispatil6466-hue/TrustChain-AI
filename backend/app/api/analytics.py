from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import User
from app.security.auth import get_current_user, require_roles
from app.services import calibration_service

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/calibration")
def calibration(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return calibration_service.overview(db)


@router.post("/calibration/update", status_code=201)
def update_calibration(db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    """Fits isotonic calibration on labelled outcomes. Applied only if it improves cross-validated Brier score."""
    return calibration_service.update(db, user)
