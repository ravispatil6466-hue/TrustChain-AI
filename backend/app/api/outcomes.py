from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Decision, Outcome, User
from app.security.auth import get_current_user, require_roles
from app.services import outcome_service

router = APIRouter(prefix="/api/outcomes", tags=["outcomes"])


class OutcomeIn(BaseModel):
    decision_id: str
    outcome_type: Literal["PAID_SUCCESSFULLY", "FRAUD_DETECTED", "PAYMENT_REJECTED", "VENDOR_VERIFICATION_FAILED", "FALSE_POSITIVE", "FALSE_NEGATIVE"]
    notes: str = Field(default="", max_length=500)


@router.post("", status_code=201)
def create(body: OutcomeIn, db: Session = Depends(get_db), user: User = Depends(require_roles("reviewer", "admin"))):
    return outcome_service.record(db, user, body.decision_id, body.outcome_type, body.notes)


@router.get("")
def list_outcomes(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), correct: bool | None = None,
                  db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    q = db.query(Outcome, Decision).join(Decision, Outcome.decision_row_id == Decision.id)
    if correct is not None:
        q = q.filter(Outcome.correct.is_(correct))
    total = q.count()
    rows = q.order_by(Outcome.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [outcome_service.outcome_view(o, d, db) for o, d in rows], "total": total, "page": page, "page_size": page_size}
