"""Deterministic document-type classification (title/filename keywords, then extracted fact types)."""
import re

DOC_TYPES = ["INVOICE", "PURCHASE_ORDER", "VENDOR_MASTER", "APPROVAL", "RECEIPT", "POLICY", "OTHER"]


def _title(filename: str, pages: list[str]) -> str:
    text = pages[0] if pages else ""
    heads = [l.strip() for l in text.splitlines()[:8] if l.strip() and ":" not in l][:5]
    return f"{filename} {' '.join(heads)}".lower().replace("_", " ").replace("-", " ")


def classify_document(filename: str, pages: list[str], fact_types: set[str]) -> str:
    t = _title(filename, pages)
    if re.search(r"goods receipt|\bgrn\b|delivery (note|receipt)|\breceipt\b", t):
        return "RECEIPT"
    if re.search(r"vendor (master|registry|list|register)|supplier (master|registry|list)|approved vendors", t):
        return "VENDOR_MASTER"
    if re.search(r"purchase order", t) and "invoice" not in t:
        return "PURCHASE_ORDER"
    if "invoice" in t or "invoice_id" in fact_types:
        return "INVOICE"
    if "vendor_status" in fact_types and "invoice_id" not in fact_types and "po_number" not in fact_types:
        return "VENDOR_MASTER"
    if "po_number" in fact_types and "po_amount" in fact_types:
        return "PURCHASE_ORDER"
    if re.search(r"approval", t) or ("approval_status" in fact_types and "invoice_amount" not in fact_types):
        return "APPROVAL"
    if "policy" in t:
        return "POLICY"
    return "OTHER"
