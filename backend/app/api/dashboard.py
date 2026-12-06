from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Decision, Document, EvidenceFact, Outcome, ReviewAction, User
from app.services import audit_service, calibration_service
from app.security.auth import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Live metrics computed from the database."""
    integ = audit_service.verify_chain(db)
    conflicts_total = missing_total = with_conflicts = 0
    for (pl,) in db.query(Decision.payload):
        n = len(pl.get("conflicting_evidence", []))
        conflicts_total += n
        with_conflicts += 1 if n else 0
        missing_total += len(pl.get("missing_evidence", []))
    by_status = dict(db.query(Document.status, func.count()).group_by(Document.status).all())
    by_type = dict(db.query(EvidenceFact.fact_type, func.count()).group_by(EvidenceFact.fact_type).all())
    return {
        "documents_total": sum(by_status.values()),
        "documents_by_status": by_status,
        "facts_total": sum(by_type.values()),
        "facts_by_type": by_type,
        "decisions_total": db.query(Decision).count(),
        "decisions_by_outcome": dict(db.query(Decision.decision, func.count()).group_by(Decision.decision).all()),
        "decisions_by_risk": dict(db.query(Decision.risk_level, func.count()).group_by(Decision.risk_level).all()),
        "pending_reviews": db.query(Decision).filter(Decision.human_review_required.is_(True), ~Decision.id.in_(db.query(ReviewAction.decision_row_id))).count(),
        "outcomes_total": db.query(Outcome).count(),
        "conflicts_total": conflicts_total,
        "missing_evidence_total": missing_total,
        "decisions_with_conflicts": with_conflicts,
        "audit_integrity": {"valid": integ["valid"], "events_checked": integ["events_checked"], "head_seq": integ["head_seq"],
                            "head_hash": integ["head_hash"], "issue_count": len(integ["issues"])},
    }


@router.get("/analytics")
def analytics(days: int = Query(30, ge=7, le=365), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Chart data for the dashboard, all computed from stored decisions, reviews and outcomes."""
    start = (datetime.now(timezone.utc) - timedelta(days=days - 1)).date()
    series = {(start + timedelta(d)).isoformat(): {"APPROVE": 0, "REVIEW": 0, "REJECT": 0} for d in range(days)}
    reviewed = dict(db.query(ReviewAction.decision_row_id, ReviewAction.final_decision).all())
    rows = db.query(Decision).order_by(Decision.id.desc()).limit(5000).all()
    system, final = {"APPROVE": 0, "REVIEW": 0, "REJECT": 0}, {"APPROVE": 0, "REJECT": 0, "AWAITING_REVIEW": 0}
    risk = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
    conflicts: dict[str, int] = {}
    severities = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    missing: dict[str, int] = {}
    for d in rows:
        day = d.created_at.date().isoformat()
        if day in series:
            series[day][d.decision] += 1
        system[d.decision] += 1
        risk[d.risk_level] = risk.get(d.risk_level, 0) + 1
        if d.id in reviewed:
            final[reviewed[d.id]] += 1
        elif d.decision == "REVIEW" or d.human_review_required:
            final["AWAITING_REVIEW"] += 1
        else:
            final[d.decision] += 1
        for c in d.payload.get("conflicting_evidence", []):
            conflicts[c["conflict_type"]] = conflicts.get(c["conflict_type"], 0) + 1
            severities[c["severity"]] = severities.get(c["severity"], 0) + 1
        for m in d.payload.get("missing_evidence", []):
            missing[m["item"]] = missing.get(m["item"], 0) + 1
    outs = db.query(Outcome).all()
    tp = sum(o.predicted_positive and o.actual_problem for o in outs)
    fp = sum(o.predicted_positive and not o.actual_problem for o in outs)
    fn = sum((not o.predicted_positive) and o.actual_problem for o in outs)
    tn = sum((not o.predicted_positive) and (not o.actual_problem) for o in outs)
    cal = calibration_service.overview(db)
    top = lambda m: [{"name": k, "count": v} for k, v in sorted(m.items(), key=lambda kv: (-kv[1], kv[0]))]
    return {
        "days": days, "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "decisions_considered": len(rows),
        "decisions_over_time": [{"date": k, **v, "total": sum(v.values())} for k, v in series.items()],
        "decision_breakdown": [{"name": k, "count": v} for k, v in system.items()],
        "final_breakdown": [{"name": k, "count": v} for k, v in final.items()],
        "risk_distribution": [{"name": k, "count": risk[k]} for k in ("LOW", "MEDIUM", "HIGH")],
        "conflict_categories": top(conflicts), "conflict_severities": [{"name": k, "count": v} for k, v in severities.items()],
        "missing_evidence_categories": top(missing),
        "predicted_vs_actual": {"n": len(outs), "matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn}, "by_prediction": [
            {"predicted": "Flagged (REVIEW/REJECT)", "actual_problem": tp, "actual_fine": fp},
            {"predicted": "Approved", "actual_problem": fn, "actual_fine": tn}]},
        "confidence_calibration": {"status": cal["status"], "n_outcomes": cal["n_outcomes"], "min_samples": cal["min_samples"],
                                   "brier": cal["calibration_shown"]["brier"], "ece": cal["calibration_shown"]["ece"], "bins": cal["calibration_shown"]["bins"]},
    }
