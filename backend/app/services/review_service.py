import logging

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Decision, ReviewAction, User
from app.services import audit_service as audit
from app.services.decision_service import resolve_decision

log = logging.getLogger("trustchain.review")
EVENT = {"APPROVE": "REVIEW_APPROVED", "REJECT": "REVIEW_REJECTED", "OVERRIDE": "REVIEW_OVERRIDDEN"}


def review_view(ra: ReviewAction, db: Session) -> dict:
    u = db.get(User, ra.reviewer_id)
    return {"id": ra.id, "action": ra.action, "final_decision": ra.final_decision, "system_decision": ra.system_decision,
            "ai_recommendation": ra.ai_recommendation, "reason": ra.reason, "reviewer_id": ra.reviewer_id,
            "reviewer": u.username if u else None, "created_at": ra.created_at.isoformat() + ("Z" if ra.created_at.tzinfo is None else "")}


def act(db: Session, user: User, ref: str, action: str, final: str | None = None, reason: str | None = None) -> dict:
    row: Decision = resolve_decision(db, ref)
    if db.query(ReviewAction).filter_by(decision_row_id=row.id).first():
        raise AppError(409, "already_reviewed", "This decision has already been reviewed; history cannot be rewritten")
    system = row.decision
    reason = (reason or "").strip() or None
    if action == "APPROVE":
        if system == "REJECT":
            raise AppError(409, "use_override", "The system decision is REJECT. Approving contradicts it, so use override with a reason")
        if system == "APPROVE" or not row.human_review_required:
            raise AppError(409, "no_review_required", "This decision does not need a review")
        final = "APPROVE"
    elif action == "REJECT":
        if system == "APPROVE":
            raise AppError(409, "use_override", "The system decision is APPROVE. Rejecting contradicts it, so use override with a reason")
        if not row.human_review_required:
            raise AppError(409, "no_review_required", "This decision does not need a review")
        final = "REJECT"
    else:  # OVERRIDE
        if final not in ("APPROVE", "REJECT"):
            raise AppError(422, "invalid_final_decision", "final_decision must be APPROVE or REJECT")
        if final == system:
            raise AppError(422, "not_an_override", f"The system decision is already {system}; use approve/reject instead")
        if not reason or len(reason) < 10:
            raise AppError(422, "reason_required", "An override requires a reason of at least 10 characters")
    ai = (row.payload.get("ai") or {}).get("recommended_decision")
    failed = [r["key"] for r in row.payload.get("policy_results", []) if r["status"] == "FAIL" and r["mandatory"]]
    with audit.transaction(db):
        ra = ReviewAction(decision_row_id=row.id, action=action, final_decision=final, system_decision=system,
                          ai_recommendation=ai, reason=reason, reviewer_id=user.id)
        db.add(ra)
        db.flush()
        audit.append_event(db, row.decision_id, EVENT[action], user, {
            "review_id": ra.id, "system_decision": system, "ai_recommendation": ai, "final_decision": final, "reason": reason,
            "risk_level": row.risk_level, "overrides_system": final != system and system != "REVIEW",
            "mandatory_policy_failures": failed})
    log.info("Review %s on %s by %s -> %s", action, row.decision_id, user.username, final)
    return review_view(ra, db)
