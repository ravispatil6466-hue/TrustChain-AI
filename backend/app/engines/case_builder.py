"""Assembles everything known about one invoice from real, uploaded evidence (no hardcoded data)."""
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.models import Document, EvidenceFact, Policy

NAME_NOISE = {"pvt", "ltd", "limited", "private", "inc", "llp", "co", "company", "corp", "the"}


def norm_id(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def norm_name(s: str) -> str:
    return " ".join(t for t in re.sub(r"[^a-z0-9 ]", " ", s.lower()).split() if t not in NAME_NOISE)


def names_match(a: str, b: str) -> bool:
    na, nb = norm_name(a), norm_name(b)
    return na == nb or SequenceMatcher(None, na, nb).ratio() >= 0.88


def to_dec(s: str | None) -> Decimal | None:
    try:
        return Decimal(s) if s is not None else None
    except (InvalidOperation, TypeError):
        return None


def account_numbers(s: str) -> set[str]:
    return set(re.findall(r"\d{6,}", re.sub(r"(?<=\d)[\s-](?=\d)", "", s)))


def approval_state(v: str) -> str:
    v = v.lower()
    if re.search(r"\b(not|un)\s*approved|reject|den(y|ied)|declin", v):
        return "rejected"
    if re.search(r"approved|granted|accepted", v):
        return "approved"
    return "pending"


def fact_dict(f: EvidenceFact, doc: Document) -> dict:
    return {"fact_id": f.fact_id, "document_id": doc.id, "filename": doc.filename, "doc_type": doc.doc_type,
            "fact_type": f.fact_type, "value": f.value, "raw_text": f.raw_text, "source_ref": f.source_ref,
            "method": f.method, "confidence": f.confidence}


def by_type(facts: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for f in facts:
        out.setdefault(f["fact_type"], []).append(f)
    return out


def first(facts: dict[str, list[dict]], t: str) -> dict | None:
    return (facts.get(t) or [None])[0]


def _record_key(ref: str) -> str:
    if ref.startswith("record "):
        return ref
    if ref.startswith("json:"):
        return ref.rsplit(".", 1)[0]
    return "doc"


def evidence_ref(f: dict) -> dict:
    return {k: f[k] for k in ("fact_id", "document_id", "filename", "fact_type", "value", "source_ref")}


@dataclass
class Case:
    doc: Document
    invoice: dict[str, list[dict]]
    po_refs: list[str]
    po: dict | None = None  # current PO bundle
    superseded_pos: list[dict] = field(default_factory=list)
    receipts: list[dict] = field(default_factory=list)
    approval_docs: list[dict] = field(default_factory=list)
    approvals: list[dict] = field(default_factory=list)  # approval_status facts from linked PO/approval docs
    has_vendor_master: bool = False
    vendor_record: dict | None = None
    vendor_match_by: str | None = None
    duplicates: list[Document] = field(default_factory=list)
    policies: list[Policy] = field(default_factory=list)

    @property
    def amount(self) -> Decimal | None:
        f = first(self.invoice, "invoice_amount")
        return to_dec(f["value"]) if f else None

    def used_facts(self) -> list[dict]:
        out = [f for fs in self.invoice.values() for f in fs]
        for b in ([self.po] if self.po else []) + self.receipts + self.approval_docs + ([self.vendor_record] if self.vendor_record else []):
            out += [f for fs in b["facts"].values() for f in fs]
        seen, uniq = set(), []
        for f in out:
            if f["fact_id"] not in seen:
                seen.add(f["fact_id"])
                uniq.append(f)
        return uniq


def _bundles(db: Session, doc_type: str) -> list[dict]:
    out = []
    for d in db.query(Document).filter(Document.doc_type == doc_type, Document.status == "PROCESSED").order_by(Document.id):
        out.append({"doc_id": d.id, "filename": d.filename, "doc_type": d.doc_type,
                    "uploaded_at": d.created_at.isoformat() if d.created_at else "", "facts": by_type([fact_dict(f, d) for f in d.facts])})
    return out


def build_case(db: Session, doc: Document) -> Case:
    facts = [fact_dict(f, doc) for f in doc.facts]
    recs = {int(m.group(1)) for f in facts if (m := re.match(r"record (\d+)$", f["source_ref"]))}
    if recs:  # multi-record CSV: analyse the first record only
        facts = [f for f in facts if f["source_ref"] == f"record {min(recs)}"]
    invoice = by_type(facts)
    refs = []
    for f in invoice.get("po_number", []):
        if norm_id(f["value"]) not in [norm_id(r) for r in refs]:
            refs.append(f["value"])
    case = Case(doc=doc, invoice=invoice, po_refs=refs)
    ref_ids = {norm_id(r) for r in refs}
    inv_id = first(invoice, "invoice_id")
    inv_norm = norm_id(inv_id["value"]) if inv_id else None

    def links(b: dict) -> bool:
        return any(norm_id(f["value"]) in ref_ids for f in b["facts"].get("po_number", [])) or \
            bool(inv_norm and any(norm_id(f["value"]) == inv_norm for f in b["facts"].get("invoice_id", [])))

    matching_pos = [b for b in _bundles(db, "PURCHASE_ORDER")
                    if any(norm_id(f["value"]) in ref_ids for f in b["facts"].get("po_number", []))]
    if matching_pos:
        case.po = max(matching_pos, key=lambda b: b["doc_id"])  # newest upload is the current record
        case.superseded_pos = [b for b in matching_pos if b is not case.po]
    case.receipts = [b for b in _bundles(db, "RECEIPT") if links(b)]
    case.approval_docs = [b for b in _bundles(db, "APPROVAL") if links(b)]
    case.approvals = [f for b in ([case.po] if case.po else []) + case.approval_docs
                      for f in b["facts"].get("approval_status", [])]

    # vendor master records (one record per CSV row / JSON object)
    records = []
    for b in _bundles(db, "VENDOR_MASTER"):
        case.has_vendor_master = True
        groups: dict[str, list[dict]] = {}
        for fs in b["facts"].values():
            for f in fs:
                groups.setdefault(_record_key(f["source_ref"]), []).append(f)
        for g in groups.values():
            t = by_type(g)
            if "vendor_id" in t or "vendor_name" in t:
                records.append({"doc_id": b["doc_id"], "filename": b["filename"], "facts": t})
    vid, vname = first(invoice, "vendor_id"), first(invoice, "vendor_name")
    by_id = [r for r in records if vid and any(norm_id(f["value"]) == norm_id(vid["value"]) for f in r["facts"].get("vendor_id", []))]
    by_nm = [r for r in records if vname and any(names_match(vname["value"], f["value"]) for f in r["facts"].get("vendor_name", []))]
    if by_id:
        case.vendor_record, case.vendor_match_by = by_id[0], "id"
    elif by_nm:
        case.vendor_record, case.vendor_match_by = by_nm[0], "name"

    if inv_norm:
        case.duplicates = [d for d in db.query(Document).filter(Document.doc_type == "INVOICE", Document.status == "PROCESSED", Document.id < doc.id)
                           if any(f.fact_type == "invoice_id" and norm_id(f.value) == inv_norm for f in d.facts)]
    case.policies = db.query(Policy).filter(Policy.enabled.is_(True)).order_by(Policy.id).all()
    return case
