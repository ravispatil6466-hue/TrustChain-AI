"""Explainable risk score and confidence. All weights are documented constants (see docs/evaluation.md).

risk_score        0-100, how dangerous it is to pay this invoice (policy failures, conflicts, missing evidence, size).
evidence_coverage 0-1, share of required evidence items that are present.
confidence        0-1, how well-supported the *decision* is: coverage, extraction reliability, rule determinacy.
                  It is NOT a model self-reported number and not a probability of being correct until calibrated."""

SEVERITY_POINTS = {"CRITICAL": 55, "HIGH": 30, "MEDIUM": 15, "LOW": 5}
CONFLICT_POINTS = {"HIGH": 20, "MEDIUM": 10, "LOW": 4}
MISSING_POINTS = {True: 10, False: 4}  # blocking?
AMOUNT_POINTS = [(1_000_000, 10), (500_000, 5)]
RISK_LEVELS = [(25, "LOW"), (55, "MEDIUM")]  # below 25 LOW, below 55 MEDIUM, else HIGH
W_COVERAGE, W_EXTRACTION, W_DETERMINACY, AI_DISAGREE_PENALTY = 0.45, 0.30, 0.25, 0.10


def risk_level(score: float) -> str:
    for limit, name in RISK_LEVELS:
        if score < limit:
            return name
    return "HIGH"


def compute_risk(policy_results: list[dict], conflicts: list[dict], missing: list[dict], amount) -> dict:
    parts = []
    for r in policy_results:
        if r["status"] == "FAIL" and r["rule_type"] != "HIGH_RISK_REVIEW":
            parts.append({"source": "policy", "detail": f"{r['name']} failed ({r['severity']})", "points": SEVERITY_POINTS[r["severity"]]})
    for c in conflicts:
        parts.append({"source": "conflict", "detail": f"{c['conflict_type']} ({c['severity']})", "points": CONFLICT_POINTS[c["severity"]]})
    for m in missing:
        parts.append({"source": "missing_evidence", "detail": f"Missing {m['item']}", "points": MISSING_POINTS[m["blocking"]]})
    if amount is not None:
        for limit, pts in AMOUNT_POINTS:
            if float(amount) >= limit:
                parts.append({"source": "amount", "detail": f"Invoice amount at or above {limit:,}", "points": pts})
                break
    score = min(100, sum(p["points"] for p in parts))
    return {"score": score, "level": risk_level(score), "breakdown": parts}


def compute_confidence(coverage: dict, used_facts: list[dict], policy_results: list[dict], ai_agrees: bool | None,
                       calibration_factor: float = 1.0, calibration_version: str = "uncalibrated") -> dict:
    cov = coverage["present"] / coverage["required"] if coverage["required"] else 0.0
    ext = sum(f["confidence"] for f in used_facts) / len(used_facts) if used_facts else 0.0
    applicable = [r for r in policy_results if r["status"] != "NOT_APPLICABLE"]
    det = sum(1 for r in applicable if r["status"] in ("PASS", "FAIL")) / len(applicable) if applicable else 0.0
    raw = W_COVERAGE * cov + W_EXTRACTION * ext + W_DETERMINACY * det
    penalty = AI_DISAGREE_PENALTY if ai_agrees is False else 0.0
    value = max(0.0, min(1.0, (raw - penalty) * calibration_factor))
    return {"value": round(value, 4), "evidence_coverage": round(cov, 4), "extraction_reliability": round(ext, 4),
            "rule_determinacy": round(det, 4), "ai_disagreement_penalty": penalty, "calibration_factor": calibration_factor,
            "calibration_version": calibration_version,
            "weights": {"coverage": W_COVERAGE, "extraction": W_EXTRACTION, "determinacy": W_DETERMINACY}}
