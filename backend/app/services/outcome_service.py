from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Decision, Outcome, User
from app.services import audit_service as audit
from app.services.decision_service import resolve_decision

# True = the invoice turned out to be problematic (the "positive" class the system tries to catch)
OUTCOME_LABELS = {"PAID_SUCCESSFULLY": False, "FALSE_POSITIVE": False, "FRAUD_DETECTED": True, "PAYMENT_REJECTED": True,
                  "VENDOR_VERIFICATION_FAILED": True, "FALSE_NEGATIVE": True}


def comparison(decision: str, outcome_type: str) -> dict:
    predicted_positive = decision != "APPROVE"  # REVIEW and REJECT both flag the invoice
    actual = OUTCOME_LABELS[outcome_type]
    return {"predicted_decision": decision, "predicted_positive": predicted_positive, "actual_problem": actual,
            "correct": predicted_positive == actual,
            "result": ("true_positive" if actual else "false_positive") if predicted_positive else ("false_negative" if actual else "true_negative")}


def outcome_view(o: Outcome, d: Decision, db: Session) -> dict:
    u = db.get(User, o.recorded_by)
    return {"id": o.id, "decision_id": d.decision_id, "decision_row_id": d.id, "invoice_number": d.invoice_number,
            "vendor_name": d.vendor_name, "outcome_type": o.outcome_type, "notes": o.notes,
            "predicted_decision": d.decision, "predicted_positive": o.predicted_positive, "actual_problem": o.actual_problem,
            "correct": o.correct, "confidence_shown": d.confidence, "confidence_raw": d.payload.get("confidence_raw", d.confidence),
            "recorded_by": u.username if u else None, "created_at": o.created_at.isoformat() + ("Z" if o.created_at.tzinfo is None else "")}


def record(db: Session, user: User, decision_ref: str, outcome_type: str, notes: str) -> dict:
    d = resolve_decision(db, decision_ref)
    if db.query(Outcome).filter_by(decision_row_id=d.id).first():
        raise AppError(409, "outcome_exists", "An outcome has already been recorded for this decision")
    cmp = comparison(d.decision, outcome_type)
    if outcome_type == "FALSE_POSITIVE" and not cmp["predicted_positive"]:
        raise AppError(422, "inconsistent_outcome", "FALSE_POSITIVE requires the system to have flagged the invoice (REVIEW or REJECT)")
    if outcome_type == "FALSE_NEGATIVE" and cmp["predicted_positive"]:
        raise AppError(422, "inconsistent_outcome", "FALSE_NEGATIVE requires the system to have approved the invoice")
    with audit.transaction(db):  # the decision row itself is never modified
        o = Outcome(decision_row_id=d.id, outcome_type=outcome_type, actual_problem=cmp["actual_problem"],
                    predicted_positive=cmp["predicted_positive"], correct=cmp["correct"], notes=notes.strip(), recorded_by=user.id)
        db.add(o)
        db.flush()
        audit.append_event(db, d.decision_id, "OUTCOME_RECORDED", user, {
            "outcome_id": o.id, "outcome_type": outcome_type, "predicted_decision": d.decision, "predicted_positive": cmp["predicted_positive"],
            "actual_problem": cmp["actual_problem"], "correct": cmp["correct"], "result": cmp["result"]})
    return {**outcome_view(o, d, db), "comparison": cmp}
