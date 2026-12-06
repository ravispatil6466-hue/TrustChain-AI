from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.decisions import _summary
from app.core.database import get_db
from app.models import Decision, ReviewAction, User
from app.security.auth import require_roles
from app.services import review_service
from app.services.decision_service import decision_view, resolve_decision

router = APIRouter(prefix="/api/reviews", tags=["reviews"])
reviewer = require_roles("reviewer", "admin")  # enforced on the server for every endpoint


class ReviewIn(BaseModel):
    reason: str | None = None


class OverrideIn(BaseModel):
    final_decision: Literal["APPROVE", "REJECT"]
    reason: str


@router.get("")
def queue(status: Literal["pending", "reviewed", "all"] = "pending", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
          db: Session = Depends(get_db), _: User = Depends(reviewer)):
    done = db.query(ReviewAction.decision_row_id)
    q = db.query(Decision)
    if status == "pending":
        q = q.filter(Decision.human_review_required.is_(True), ~Decision.id.in_(done))
    elif status == "reviewed":
        q = q.filter(Decision.id.in_(done))
    else:
        q = q.filter((Decision.human_review_required.is_(True)) | (Decision.id.in_(done)))
    total = q.count()
    rows = q.order_by(Decision.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = []
    for d in rows:
        ra = db.query(ReviewAction).filter_by(decision_row_id=d.id).first()
        top = [c["conflict_type"] for c in d.payload.get("conflicting_evidence", [])][:3]
        items.append({**_summary(d, "REVIEWED" if ra else "PENDING"), "reason_codes": d.payload.get("reason_codes", []),
                      "recommended_action": d.payload.get("recommended_action"), "conflict_types": top,
                      "review": review_service.review_view(ra, db) if ra else None})
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/{ref}/approve")
def approve(ref: str, body: ReviewIn | None = None, db: Session = Depends(get_db), user: User = Depends(reviewer)):
    return review_service.act(db, user, ref, "APPROVE", reason=(body.reason if body else None))


@router.post("/{ref}/reject")
def reject(ref: str, body: ReviewIn | None = None, db: Session = Depends(get_db), user: User = Depends(reviewer)):
    return review_service.act(db, user, ref, "REJECT", reason=(body.reason if body else None))


@router.post("/{ref}/override")
def override(ref: str, body: OverrideIn, db: Session = Depends(get_db), user: User = Depends(reviewer)):
    return review_service.act(db, user, ref, "OVERRIDE", final=body.final_decision, reason=body.reason)
