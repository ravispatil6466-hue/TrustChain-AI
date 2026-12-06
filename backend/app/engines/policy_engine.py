"""Deterministic procurement policy evaluation. Policies live in the database (seeded from data/policies),
never in prompts. Each result is PASS | FAIL | INSUFFICIENT_EVIDENCE | NOT_APPLICABLE."""
from decimal import Decimal

from app.engines.case_builder import Case, approval_state, evidence_ref, first, to_dec


def _r(p, status, message, evidence=None):
    return {"policy_id": p.id, "key": p.key, "name": p.name, "rule_type": p.rule_type, "status": status,
            "mandatory": p.mandatory, "severity": p.severity, "on_fail": p.on_fail, "message": message,
            "evidence": [evidence_ref(e) for e in (evidence or [])]}


def _amount_tolerance(p, case: Case, conflicts, missing):
    ia = first(case.invoice, "invoice_amount")
    pa = first(case.po["facts"], "po_amount") if case.po else None
    if not (ia and pa):
        return _r(p, "INSUFFICIENT_EVIDENCE", "Invoice amount or purchase order amount is unavailable.")
    a, b = to_dec(ia["value"]), to_dec(pa["value"])
    if a is None or b is None:
        return _r(p, "INSUFFICIENT_EVIDENCE", "An amount could not be read as a number.", [ia, pa])
    tol = Decimal(str(p.params.get("tolerance_pct", 0)))
    pct = abs(a - b) / b * 100 if b else Decimal(100)
    if pct <= tol:
        return _r(p, "PASS", f"Invoice differs from the PO by {pct:.2f}%, within the {tol}% tolerance.", [ia, pa])
    return _r(p, "FAIL", f"Invoice differs from the PO by {pct:.2f}%, above the {tol}% tolerance.", [ia, pa])


def _vendor_registered(p, case: Case, conflicts, missing):
    if not case.has_vendor_master:
        return _r(p, "INSUFFICIENT_EVIDENCE", "No vendor master record has been uploaded.")
    iv = first(case.invoice, "vendor_name") or first(case.invoice, "vendor_id")
    if not case.vendor_record:
        return _r(p, "FAIL", "The vendor was not found in the vendor master.", [iv] if iv else [])
    st = first(case.vendor_record["facts"], "vendor_status")
    allowed = {s.lower() for s in p.params.get("allowed_statuses", [])}
    ev = [e for e in (iv, st, first(case.vendor_record["facts"], "vendor_id")) if e]
    if st and st["value"].strip().lower() not in allowed:
        return _r(p, "FAIL", f"Vendor status is '{st['value']}', which is not an allowed status.", ev)
    return _r(p, "PASS", f"Vendor found in the vendor master (matched by {case.vendor_match_by})" + (f" with status '{st['value']}'." if st else "."), ev)


def _approval_required(p, case: Case, conflicts, missing):
    amt = case.amount
    if amt is None:
        return _r(p, "INSUFFICIENT_EVIDENCE", "Invoice amount is unavailable, so the approval requirement cannot be determined.")
    if float(amt) <= float(p.params.get("threshold_amount", 0)):
        return _r(p, "NOT_APPLICABLE", "Invoice is below the approval threshold.")
    if not case.approvals:
        return _r(p, "INSUFFICIENT_EVIDENCE", "Approval is required but no approval record was found.")
    states = {approval_state(f["value"]) for f in case.approvals}
    if "rejected" in states:
        return _r(p, "FAIL", "An approval record shows the purchase was rejected.", case.approvals)
    if "approved" in states:
        return _r(p, "PASS", "A valid approval record exists.", case.approvals)
    return _r(p, "FAIL", "Approval is still pending.", case.approvals)


def _receipt_required(p, case: Case, conflicts, missing):
    amt = case.amount
    if amt is None:
        return _r(p, "INSUFFICIENT_EVIDENCE", "Invoice amount is unavailable.")
    if float(amt) <= float(p.params.get("threshold_amount", 0)):
        return _r(p, "NOT_APPLICABLE", "Invoice is below the goods-receipt threshold.")
    if case.receipts:
        return _r(p, "PASS", "A goods receipt note exists.", [f for b in case.receipts for fs in b["facts"].values() for f in fs][:3])
    return _r(p, "INSUFFICIENT_EVIDENCE", "A goods receipt is required but none was found.")


def _duplicate(p, case: Case, conflicts, missing):
    if not first(case.invoice, "invoice_id"):
        return _r(p, "INSUFFICIENT_EVIDENCE", "Invoice number is unavailable, so duplicates cannot be checked.")
    if case.duplicates:
        d = case.duplicates[0]
        return _r(p, "FAIL", f"Invoice number already appears in earlier document #{d.id} ({d.filename}).", [first(case.invoice, "invoice_id")])
    return _r(p, "PASS", "No earlier invoice with the same number was found.", [first(case.invoice, "invoice_id")])


def _mandatory_docs(p, case: Case, conflicts, missing):
    present = {"PURCHASE_ORDER": bool(case.po), "VENDOR_MASTER": case.has_vendor_master,
               "APPROVAL": bool(case.approvals), "RECEIPT": bool(case.receipts)}
    absent = [t for t in p.params.get("required_types", []) if not present.get(t, False)]
    if absent:
        return _r(p, "FAIL", "Mandatory documents missing: " + ", ".join(absent) + ".")
    return _r(p, "PASS", "All mandatory documents are present.")


HANDLERS = {"AMOUNT_TOLERANCE": _amount_tolerance, "VENDOR_REGISTERED": _vendor_registered,
            "APPROVAL_REQUIRED": _approval_required, "RECEIPT_REQUIRED": _receipt_required,
            "DUPLICATE_INVOICE": _duplicate, "MANDATORY_DOCUMENTS": _mandatory_docs}


def evaluate_policies(case: Case, conflicts: list[dict], missing: list[dict]) -> list[dict]:
    return [HANDLERS[p.rule_type](p, case, conflicts, missing) for p in case.policies if p.rule_type in HANDLERS]


def apply_risk_policies(case: Case, results: list[dict], risk_level: str) -> list[dict]:
    """Policies that depend on the computed risk level (evaluated after the risk engine)."""
    for p in case.policies:
        if p.rule_type == "HIGH_RISK_REVIEW":
            hit = risk_level in p.params.get("risk_levels", ["HIGH"])
            results.append(_r(p, "FAIL" if hit else "PASS",
                              f"Risk level is {risk_level}; " + ("human review is required." if hit else "no extra review is required.")))
    return results
