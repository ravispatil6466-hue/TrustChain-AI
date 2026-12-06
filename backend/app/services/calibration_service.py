import logging

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.engines.calibration import (apply_isotonic, calibration_metrics, classification_metrics,
                                     cross_validated_predictions, fit_isotonic)
from app.models import CalibrationModel, Decision, Outcome, ReviewAction, User
from app.services import audit_service as audit

log = logging.getLogger("trustchain.calibration")
METHOD = "isotonic_pav"


def labelled_rows(db: Session) -> list[dict]:
    q = db.query(Outcome, Decision).join(Decision, Outcome.decision_row_id == Decision.id).order_by(Decision.id)
    return [{"decision_id": d.decision_id, "shown": d.confidence, "raw": d.payload.get("confidence_raw", d.confidence),
             "predicted_positive": o.predicted_positive, "actual_problem": o.actual_problem, "correct": o.correct} for o, d in q]


def active_model(db: Session) -> CalibrationModel | None:
    return db.query(CalibrationModel).filter(CalibrationModel.applied.is_(True)).order_by(CalibrationModel.version.desc()).first()


def apply_calibration(db: Session, raw: float) -> tuple[float, str]:
    """Used for FUTURE decisions only; stored decisions are never rewritten."""
    m = active_model(db)
    if not m:
        return raw, "uncalibrated"
    return round(float(apply_isotonic(m.params, [raw])[0]), 4), f"v{m.version}"


def _view(m: CalibrationModel) -> dict:
    return {"id": m.id, "version": m.version, "method": m.method, "applied": m.applied, "n_samples": m.n_samples, "metrics": m.metrics,
            "created_at": m.created_at.isoformat() + ("Z" if m.created_at.tzinfo is None else "")}


def update(db: Session, user: User) -> dict:
    s = get_settings()
    rows = labelled_rows(db)
    n = len(rows)
    right = sum(r["correct"] for r in rows)
    if n < s.calibration_min_samples:
        raise AppError(409, "insufficient_data", f"Calibration needs at least {s.calibration_min_samples} labelled outcomes; {n} recorded")
    if min(right, n - right) < s.calibration_min_per_class:
        raise AppError(409, "insufficient_data", f"Calibration needs at least {s.calibration_min_per_class} correct and {s.calibration_min_per_class} "
                       f"incorrect predictions among the outcomes (have {right} correct, {n - right} incorrect)")
    conf, correct = [r["raw"] for r in rows], [r["correct"] for r in rows]
    bins = s.calibration_bins
    params = fit_isotonic(conf, correct)
    before = calibration_metrics(conf, correct, bins)
    in_sample = calibration_metrics(apply_isotonic(params, conf).tolist(), correct, bins)
    cv = calibration_metrics(cross_validated_predictions(conf, correct, min(s.calibration_cv_folds, n)), correct, bins)
    improved = cv["brier"] < before["brier"] - 1e-9  # judged out-of-sample, never on the training data
    metrics = {"before": before, "after_cross_validated": cv, "after_in_sample": in_sample, "improved": improved,
               "criterion": "cross-validated Brier score must be strictly lower than the raw confidence's Brier score"}
    with audit.transaction(db):
        version = (db.query(CalibrationModel).filter(CalibrationModel.applied.is_(True)).count() + 1) if improved else None
        m = CalibrationModel(version=version, method=METHOD, applied=improved, n_samples=n, params=params, metrics=metrics, created_by=user.id)
        db.add(m)
        db.flush()
        audit.append_event(db, "SYSTEM", "CALIBRATION_UPDATED", user, {
            "applied": improved, "version": version, "method": METHOD, "n_samples": n, "brier_before": before["brier"],
            "brier_after_cross_validated": cv["brier"], "ece_before": before["ece"], "ece_after_cross_validated": cv["ece"]})
    log.info("Calibration attempt: applied=%s version=%s n=%s brier %s -> %s (cv)", improved, version, n, before["brier"], cv["brier"])
    return _view(m)


def overview(db: Session) -> dict:
    s = get_settings()
    rows = labelled_rows(db)
    n = len(rows)
    right = sum(r["correct"] for r in rows)
    models = db.query(CalibrationModel).order_by(CalibrationModel.id.desc()).all()
    active = active_model(db)
    last = models[0] if models else None
    if active:
        status = "CALIBRATED"
        mm = active.metrics
        msg = (f"Calibration v{active.version} is active (fitted on {active.n_samples} outcomes). Measured out-of-sample, Brier score "
               f"went from {mm['before']['brier']} to {mm['after_cross_validated']['brier']} and ECE from {mm['before']['ece']} to "
               f"{mm['after_cross_validated']['ece']}. It applies to new decisions only.")
        claim = f"A calibration update (v{active.version}) was applied and its improvement was measured out-of-sample."
    elif n < s.calibration_min_samples or min(right, n - right) < s.calibration_min_per_class:
        status = "INSUFFICIENT_DATA"
        msg = (f"{n} labelled outcome(s) recorded; at least {s.calibration_min_samples} are needed, including {s.calibration_min_per_class} correct and "
               f"{s.calibration_min_per_class} incorrect predictions. No calibration has been applied.")
        claim = "No calibration update has been applied. The system has not learned from feedback."
    elif last and not last.applied:
        status = "CALIBRATION_NOT_BENEFICIAL"
        msg = (f"The last calibration attempt was not applied: cross-validated Brier {last.metrics['after_cross_validated']['brier']} did not beat "
               f"the raw {last.metrics['before']['brier']}. Confidence is unchanged.")
        claim = "A calibration was tried but did not improve measured accuracy, so nothing was applied. The system has not learned from feedback."
    else:
        status = "READY_TO_CALIBRATE"
        msg = f"{n} labelled outcomes are available. Run a calibration to test whether it improves confidence reliability."
        claim = "No calibration update has been applied yet."
    reviews = db.query(ReviewAction).all()
    overrides = [r for r in reviews if r.action == "OVERRIDE"]
    return {
        "status": status, "message": msg, "learning_claim": claim, "n_outcomes": n, "min_samples": s.calibration_min_samples,
        "min_per_class": s.calibration_min_per_class, "sufficient_data": status != "INSUFFICIENT_DATA",
        "classification": classification_metrics([r["predicted_positive"] for r in rows], [r["actual_problem"] for r in rows]),
        "calibration_shown": calibration_metrics([r["shown"] for r in rows], [r["correct"] for r in rows], s.calibration_bins),
        "calibration_raw": calibration_metrics([r["raw"] for r in rows], [r["correct"] for r in rows], s.calibration_bins),
        "active_calibration": _view(active) if active else None, "history": [_view(m) for m in models],
        "human_overrides": {"reviews": len(reviews), "overrides": len(overrides), "override_rate": round(len(overrides) / len(reviews), 4) if reviews else None},
        "definitions": {
            "positive_class": "Invoice turned out to be problematic. The system predicts positive when its decision is REVIEW or REJECT.",
            "correct": "The prediction matched the real outcome.",
            "brier": "Mean squared gap between confidence and correctness (lower is better).",
            "ece": f"Expected calibration error over {s.calibration_bins} equal-width bins (lower is better).",
        },
    }
