from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import AuditEvent, Decision, User
from app.security.auth import require_roles
from app.services import audit_service as audit

router = APIRouter(prefix="/api/audit", tags=["audit"])
staff = require_roles("admin", "reviewer")


class VerifyIn(BaseModel):
    expected_head_hash: str | None = Field(default=None, min_length=64, max_length=64)
    expected_head_seq: int | None = Field(default=None, ge=0)


@router.get("")
def list_events(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200), event_type: str | None = None,
                decision_id: str | None = None, db: Session = Depends(get_db), _: User = Depends(staff)):
    q = db.query(AuditEvent)
    if event_type:
        q = q.filter(AuditEvent.event_type == event_type.upper())
    if decision_id:
        q = q.filter(AuditEvent.decision_id == decision_id.upper())
    total = q.count()
    rows = q.order_by(AuditEvent.seq.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {"items": [audit.event_view(e) for e in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/verify")
def verify(body: VerifyIn | None = None, db: Session = Depends(get_db), _: User = Depends(staff)):
    body = body or VerifyIn()
    return audit.verify_chain(db, body.expected_head_hash, body.expected_head_seq)


@router.get("/{decision_id}")
def decision_events(decision_id: str, db: Session = Depends(get_db), _: User = Depends(staff)):
    did = decision_id.upper()
    rows = db.query(AuditEvent).filter(AuditEvent.decision_id == did).order_by(AuditEvent.seq).all()
    if not rows and not db.query(Decision).filter(Decision.decision_id == did).first():
        raise AppError(404, "not_found", "No audit events or decision found for this id")
    return {"decision_id": did, "events": [audit.event_view(e) for e in rows], "total": len(rows)}
