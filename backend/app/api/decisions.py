from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import Decision, Outcome, ReviewAction, User
from app.security.auth import get_current_user
from app.services import decision_service

router = APIRouter(prefix="/api/decisions", tags=["decisions"])


class AnalyzeIn(BaseModel):
    invoice_document_id: int
    use_ai: bool = True


def _summary(d: Decision, review_status: str | None = None) -> dict:
    return {"id": d.id, "decision_id": d.decision_id, "invoice_document_id": d.invoice_document_id, "invoice_number": d.invoice_number,
            "vendor_name": d.vendor_name, "amount": d.amount, "decision": d.decision, "risk_level": d.risk_level,
            "risk_score": d.risk_score, "confidence": d.confidence, "human_review_required": d.human_review_required,
            "ai_status": d.ai_status,
            "review_status": review_status or ("PENDING" if d.human_review_required else "NOT_REQUIRED"), "created_at": d.created_at.isoformat() + ("Z" if d.created_at.tzinfo is None else "")}


@router.post("/analyze", status_code=201)
def analyze(body: AnalyzeIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return decision_service.decision_view(decision_service.analyze(db, user, body.invoice_document_id, body.use_ai))


@router.get("")
def list_decisions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), decision: str | None = None,
                   risk_level: str | None = None, review_status: str | None = None, q: str | None = Query(None, max_length=100), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    query = db.query(Decision)
    if decision:
        query = query.filter(Decision.decision == decision.upper())
    if risk_level:
        query = query.filter(Decision.risk_level == risk_level.upper())
    if q:
        term = q.strip()
        query = query.filter(or_(Decision.invoice_number.contains(term, autoescape=True), Decision.vendor_name.contains(term, autoescape=True),
                                 Decision.decision_id.contains(term.upper(), autoescape=True)))
    done = db.query(ReviewAction.decision_row_id)
    if review_status:
        rs = review_status.upper()
        if rs == "REVIEWED":
            query = query.filter(Decision.id.in_(done))
        elif rs == "PENDING":
            query = query.filter(Decision.human_review_required.is_(True), ~Decision.id.in_(done))
        elif rs == "NOT_REQUIRED":
            query = query.filter(Decision.human_review_required.is_(False), ~Decision.id.in_(done))
    total = query.count()
    rows = query.order_by(Decision.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    reviewed = {i for (i,) in db.query(ReviewAction.decision_row_id).filter(ReviewAction.decision_row_id.in_([r.id for r in rows]))}
    return {"items": [_summary(r, "REVIEWED" if r.id in reviewed else None) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/conflicts")
def list_conflicts(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    out = []
    for d in db.query(Decision).order_by(Decision.id.desc()).limit(200):
        for c in d.payload.get("conflicting_evidence", []):
            out.append({"decision_id": d.decision_id, "decision_row_id": d.id, "invoice_number": d.invoice_number,
                        "vendor_name": d.vendor_name, **c})
    return {"items": out, "total": len(out)}


@router.get("/{ref}")
def get_decision(ref: str, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    from app.services.outcome_service import outcome_view
    from app.services.review_service import review_view
    row = decision_service.resolve_decision(db, ref)
    ra = db.query(ReviewAction).filter_by(decision_row_id=row.id).first()
    oc = db.query(Outcome).filter_by(decision_row_id=row.id).first()
    return {**decision_service.decision_view(row), "review": review_view(ra, db) if ra else None,
            "review_status": "REVIEWED" if ra else ("PENDING" if row.human_review_required else "NOT_REQUIRED"),
            "outcome": outcome_view(oc, row, db) if oc else None}
