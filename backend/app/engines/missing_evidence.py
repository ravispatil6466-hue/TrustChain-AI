"""Missing-evidence detection. 'Missing' means required evidence is absent; present-but-failing evidence is a policy failure."""
from app.engines.case_builder import Case, first


def _threshold(case: Case, rule_type: str) -> float | None:
    for p in case.policies:
        if p.rule_type == rule_type:
            return float(p.params.get("threshold_amount", 0))
    return None


def detect_missing(case: Case) -> tuple[list[dict], dict]:
    items: list[dict] = []
    checks: list[tuple[str, bool]] = []

    def need(key: str, present: bool, doc_type: str, why: str, blocking: bool = True):
        checks.append((key, present))
        if not present:
            items.append({"item": key, "document_type": doc_type, "reason": why, "blocking": blocking,
                          "severity": "HIGH" if blocking else "LOW"})

    inv = case.invoice
    need("INVOICE_ID", bool(first(inv, "invoice_id")), "INVOICE", "The invoice number could not be found, so the invoice cannot be checked for duplicates.")
    need("INVOICE_AMOUNT", bool(first(inv, "invoice_amount")), "INVOICE", "The invoice amount could not be found, so it cannot be matched to a purchase order.")
    need("VENDOR_NAME", bool(first(inv, "vendor_name")), "INVOICE", "The vendor name could not be found, so the vendor cannot be verified.")

    if not case.po_refs:
        need("PURCHASE_ORDER", False, "PURCHASE_ORDER", "The invoice cites no purchase order number, so a three-way match is impossible.")
    elif not case.po:
        need("PURCHASE_ORDER", False, "PURCHASE_ORDER", f"Purchase order {', '.join(case.po_refs)} is cited by the invoice but no matching purchase order document was uploaded.")
    else:
        need("PURCHASE_ORDER", True, "PURCHASE_ORDER", "")
        need("PO_AMOUNT", bool(first(case.po["facts"], "po_amount")), "PURCHASE_ORDER", "The purchase order has no readable amount, so amounts cannot be compared.")

    need("VENDOR_VERIFICATION", case.has_vendor_master, "VENDOR_MASTER", "No vendor master or registration record is available, so the vendor cannot be verified as registered.")

    amt = case.amount
    ap_t, rc_t = _threshold(case, "APPROVAL_REQUIRED"), _threshold(case, "RECEIPT_REQUIRED")
    if ap_t is not None and amt is not None and float(amt) > ap_t:
        need("APPROVAL", bool(case.approvals), "APPROVAL", f"Invoices above {ap_t:,.0f} require a recorded approval, and none was found.")
    if rc_t is not None and amt is not None and float(amt) > rc_t:
        need("RECEIPT", bool(case.receipts), "RECEIPT", f"Invoices above {rc_t:,.0f} require a goods receipt note confirming delivery, and none was found.")
    need("POLICY_RECORDS", any(p.mandatory for p in case.policies), "POLICY", "No enabled mandatory procurement policies exist, so the invoice cannot be assessed against company rules.")

    coverage = {"required": len(checks), "present": sum(1 for _, p in checks if p),
                "items": [{"item": k, "present": p} for k, p in checks]}
    return items, coverage
