"""Deterministic evidence extraction. No LLM is involved on Day 1: every fact is a literal
label/value pair found in the source, with its location and a rule-based confidence.

Confidence policy (documented, measurable):
  structured field (CSV/JSON key)      -> 0.95
  label match in free text (regex)     -> 0.85
  value could not be normalized        -> 0.60 (raw value kept)
"""
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.services.text_extraction import Unit

# Order matters: more specific rules first.
RULES: list[tuple[str, str]] = [
    ("po_amount", r"\b(purchase order|po)\b.*\b(amount|value|total)\b"),
    ("tax_amount", r"\b(gst|tax|vat|igst|cgst|sgst)\b"),
    ("due_date", r"\bdue\s*date\b|\bpayment\s*due\b|^due$"),
    ("invoice_date", r"\binvoice\s*date\b|^date$|\bissue\s*date\b|\bdate of invoice\b"),
    ("invoice_id", r"\binvoice\b.*\b(no|number|id|num|#)\b|^invoice$"),
    ("po_number", r"\b(purchase order|po)\b.*\b(no|number|id|num|ref|reference|#)\b|^(purchase order|po)$"),
    ("payment_details", r"\b(payment|bank|account|ifsc|upi|beneficiary)\b"),
    ("vendor_status", r"\b(vendor|supplier)s?\b.*\bstatus\b|\bregistration\b|\bregistered\b|^status$"),
    ("vendor_id", r"\b(vendor|supplier)\b.*\b(id|code|no|number)\b"),
    ("vendor_name", r"\b(vendor|supplier)\b|\bbilled by\b|\bbill from\b"),
    ("approved_by", r"\bapproved\s*by\b|\bapprover\b"),
    ("approval_status", r"\bapprov"),
    ("invoice_amount", r"\binvoice\s*(amount|total|value)\b|\btotal\s*amount\b|\bgrand\s*total\b|\bamount\s*(due|payable)\b|\btotal\b"),
]
COMPILED = [(t, re.compile(p, re.I)) for t, p in RULES]
AMOUNT_TYPES = {"po_amount", "tax_amount", "invoice_amount"}
DATE_TYPES = {"due_date", "invoice_date"}
ID_TYPES = {"invoice_id", "po_number", "vendor_id"}
DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"]
AMOUNT_RE = re.compile(r"(₹|rs\.?|inr|usd|\$)?\s*(-?\d[\d,]*(?:\.\d+)?)", re.I)
CURRENCY = {"₹": "INR", "rs": "INR", "rs.": "INR", "inr": "INR", "usd": "USD", "$": "USD"}


@dataclass
class Fact:
    fact_type: str
    value: str
    raw_text: str
    currency: str | None
    source_ref: str
    method: str
    confidence: float


def classify(label: str) -> str | None:
    lab = re.sub(r"\s+", " ", label.strip().lower())
    for t, rx in COMPILED:
        if rx.search(lab):
            return t
    return None


def parse_amount(raw: str) -> tuple[str, str | None] | None:
    m = AMOUNT_RE.search(raw)
    if not m:
        return None
    try:
        val = Decimal(m.group(2).replace(",", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    return str(val), CURRENCY.get((m.group(1) or "").lower())


def parse_date(raw: str) -> str | None:
    s = raw.strip()
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    return None


def extract_facts(units: list[Unit]) -> list[Fact]:
    facts: list[Fact] = []
    for u in units:
        t = classify(u.label)
        if t is None:
            continue
        raw = u.value.strip()
        if u.structured:
            method = "json_key_mapping" if u.ref.startswith("json:") else "csv_column_mapping"
        else:
            method = "label_regex"
        conf = 0.95 if u.structured else 0.85
        value, currency = raw, None
        if t in AMOUNT_TYPES:
            parsed = parse_amount(raw)
            if parsed:
                value, currency = parsed
            else:
                conf = 0.60
        elif t in DATE_TYPES:
            iso = parse_date(raw)
            if iso:
                value = iso
            else:
                conf = 0.60
        elif t in ID_TYPES:
            value = raw.strip(" .,;").upper()
        if not value:
            continue
        facts.append(Fact(t, value[:500], raw[:500], currency, u.ref, method, conf))
    return facts
