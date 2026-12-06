"""Deterministic decision, AI verification and explanation. The AI layer can only make a decision stricter,
and only from APPROVE to REVIEW; mandatory policies are never relaxed or overridden."""
STRICT = {"APPROVE": 0, "REVIEW": 1, "REJECT": 2}
POLICY_CODES = {"AMOUNT_TOLERANCE": "AMOUNT_OUT_OF_TOLERANCE", "VENDOR_REGISTERED": "VENDOR_NOT_REGISTERED",
                "APPROVAL_REQUIRED": "APPROVAL_NOT_GRANTED", "RECEIPT_REQUIRED": "RECEIPT_MISSING",
                "DUPLICATE_INVOICE": "DUPLICATE_INVOICE", "MANDATORY_DOCUMENTS": "MANDATORY_DOCUMENT_MISSING",
                "HIGH_RISK_REVIEW": "HIGH_RISK_REQUIRES_REVIEW"}
ACTIONS = [
    ("DUPLICATE_INVOICE", "Reject as a duplicate and confirm with the vendor that only one invoice was issued"),
    ("VENDOR_NOT_REGISTERED", "Do not pay; complete vendor onboarding and verification first"),
    ("PAYMENT_MISMATCH", "Verify the bank details with the vendor through a known, independent contact before paying"),
    ("APPROVAL_CONFLICT", "Resolve the conflicting approval records with the approver"),
    ("AMOUNT_MISMATCH", "Request a corrected purchase order or a corrected invoice"),
    ("AMOUNT_OUT_OF_TOLERANCE", "Request a corrected purchase order or a corrected invoice"),
    ("VENDOR_MISMATCH", "Confirm the vendor identity with procurement before proceeding"),
    ("VENDOR_ID_MISMATCH", "Confirm the vendor identity with procurement before proceeding"),
    ("MISSING_PURCHASE_ORDER", "Obtain the purchase order before processing this invoice"),
    ("APPROVAL_NOT_GRANTED", "Obtain the required approval"),
    ("MISSING_APPROVAL", "Obtain the required approval"),
    ("MISSING_RECEIPT", "Obtain the goods receipt note confirming delivery"),
    ("MISSING_VENDOR_VERIFICATION", "Obtain a vendor master record to verify the vendor"),
]


def decide(policy_results: list[dict], conflicts: list[dict], missing: list[dict], risk_level: str) -> dict:
    codes: list[str] = []
    reject = review = False
    for r in policy_results:
        if r["status"] == "FAIL" and r["mandatory"]:
            codes.append(POLICY_CODES[r["rule_type"]])
            if r["on_fail"] == "REJECT":
                reject = True
            else:
                review = True
        elif r["status"] == "INSUFFICIENT_EVIDENCE" and r["mandatory"]:
            review = True  # never auto-approve when a mandatory rule could not be evaluated
    for c in conflicts:
        codes.append(c["conflict_type"])
        if c["severity"] in ("HIGH", "MEDIUM"):
            review = True
    for m in missing:
        codes.append("MISSING_" + m["item"])
        if m["blocking"]:
            review = True
    if risk_level == "HIGH":
        review = True
    decision = "REJECT" if reject else "REVIEW" if review else "APPROVE"
    return {"decision": decision, "reason_codes": list(dict.fromkeys(codes))}


def verify_ai(det_decision: str, ai: dict | None, valid_fact_ids: set[str]) -> dict:
    """Returns {final_decision, actions, invalid_citations, agrees, passed}. Mandatory-policy outcomes are final."""
    if not ai:
        return {"final_decision": det_decision, "actions": [], "invalid_citations": [], "agrees": None, "passed": True}
    actions, final = [], det_decision
    invalid = [c for c in ai.get("cited_fact_ids", []) if c not in valid_fact_ids]
    rec = ai["recommended_decision"]
    if STRICT[rec] > STRICT[det_decision]:
        if det_decision == "APPROVE":
            final = "REVIEW"
            actions.append("AI_ESCALATION_ACCEPTED: AI flagged concerns, so automatic approval was downgraded to REVIEW")
        else:
            actions.append("AI_REJECT_NOT_ENFORCEABLE: only mandatory policies can force a rejection; REVIEW kept")
    elif STRICT[rec] < STRICT[det_decision]:
        actions.append(f"AI_RELAXATION_BLOCKED: AI suggested {rec} but deterministic rules require {det_decision}")
    if invalid:
        actions.append(f"INVALID_CITATIONS_REMOVED: {', '.join(invalid)}")
    blocked = any(a.startswith(("AI_RELAXATION_BLOCKED", "AI_REJECT_NOT_ENFORCEABLE")) for a in actions)
    return {"final_decision": final, "actions": actions, "invalid_citations": invalid, "agrees": rec == det_decision,
            "passed": not blocked and not invalid}


def recommended_action(decision: str, codes: list[str]) -> str:
    for code, text in ACTIONS:
        if code in codes:
            return text
    if decision == "APPROVE":
        return "Proceed to payment"
    return "Send to a reviewer for a manual check"


def build_explanation(decision: str, risk: dict, confidence: dict, policy_results, conflicts, missing, supporting, action, notes) -> dict:
    failed = [r for r in policy_results if r["status"] == "FAIL"]
    unknown = [r for r in policy_results if r["status"] == "INSUFFICIENT_EVIDENCE"]
    parts = [f"Decision: {decision} (risk {risk['level']}, score {risk['score']}/100)."]
    if failed:
        parts.append("Policies failed: " + "; ".join(r["name"] for r in failed) + ".")
    if conflicts:
        parts.append(f"{len(conflicts)} conflict(s) found: " + ", ".join(c["conflict_type"] for c in conflicts) + ".")
    if missing:
        parts.append("Missing evidence: " + ", ".join(m["item"] for m in missing) + ".")
    if not (failed or conflicts or missing or unknown):
        parts.append("All applicable policies passed and the evidence is consistent.")
    parts.append(f"Next: {action}.")
    return {
        "summary": " ".join(parts),
        "what_was_decided": f"{decision} with {risk['level']} risk",
        "supporting_evidence": [f"{e['fact_type']} = {e['value']} ({e['filename']}, {e['source_ref']})" for e in supporting[:12]],
        "conflicting_evidence": [c["explanation"] for c in conflicts],
        "policies_evaluated": [{"key": r["key"], "status": r["status"], "message": r["message"]} for r in policy_results],
        "missing_information": [f"{m['item']}: {m['reason']}" for m in missing],
        "confidence_factors": [
            f"Evidence coverage {confidence['evidence_coverage']:.0%} (weight {confidence['weights']['coverage']})",
            f"Extraction reliability {confidence['extraction_reliability']:.0%} (weight {confidence['weights']['extraction']})",
            f"Rule determinacy {confidence['rule_determinacy']:.0%} (weight {confidence['weights']['determinacy']})",
        ] + ([f"AI disagreement penalty {confidence['ai_disagreement_penalty']}"] if confidence["ai_disagreement_penalty"] else []),
        "notes": [n["message"] for n in notes],
        "next_steps": [action],
    }
