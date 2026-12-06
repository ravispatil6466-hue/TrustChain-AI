"""Deterministic contradiction detection.
Rules: a conflict needs TWO present values that disagree. A missing value is never a conflict (it is reported as
missing evidence); an older superseded record is reported as a note, not a conflict."""
import re
from decimal import Decimal

from app.engines.case_builder import (Case, account_numbers, approval_state, evidence_ref, first, names_match,
                                      norm_id, to_dec)

ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _c(ctype, a, b, severity, explanation):
    return {"conflict_detected": True, "conflict_type": ctype, "evidence_a": evidence_ref(a),
            "evidence_b": evidence_ref(b), "severity": severity, "explanation": explanation}


def _sev_pct(pct: Decimal) -> str:
    return "HIGH" if pct > 10 else "MEDIUM" if pct > 2 else "LOW"


def detect_conflicts(case: Case) -> tuple[list[dict], list[dict]]:
    conflicts: list[dict] = []
    notes: list[dict] = []
    inv = case.invoice

    # internal inconsistencies inside the invoice itself
    for t, sev, label in (("invoice_amount", "HIGH", "invoice amounts"), ("invoice_id", "HIGH", "invoice numbers"),
                          ("invoice_date", "MEDIUM", "invoice dates"), ("vendor_name", "HIGH", "vendor names")):
        vals = inv.get(t, [])
        for other in vals[1:]:
            same = names_match(vals[0]["value"], other["value"]) if t == "vendor_name" else vals[0]["value"] == other["value"]
            if not same:
                conflicts.append(_c("INTERNAL_INCONSISTENCY", vals[0], other, sev,
                                    f"The invoice states different {label}: {vals[0]['value']} vs {other['value']}"))
                break

    po = case.po
    ia, pa = first(inv, "invoice_amount"), first(po["facts"], "po_amount") if po else None
    if ia and pa:
        a, p = to_dec(ia["value"]), to_dec(pa["value"])
        if a is not None and p is not None and abs(a - p) > Decimal("0.005"):
            pct = (abs(a - p) / p * 100) if p else Decimal(100)
            conflicts.append(_c("AMOUNT_MISMATCH", ia, pa, _sev_pct(pct),
                                f"Invoice amount {a:,.2f} differs from purchase order amount {p:,.2f} ({pct:.1f}%)"))
    elif po and not pa:
        notes.append({"kind": "NOT_COMPARED", "message": "Purchase order has no amount, so amounts were not compared (reported as missing evidence)."})
    elif ia and not po:
        notes.append({"kind": "NOT_COMPARED", "message": "No matching purchase order, so amounts were not compared (reported as missing evidence)."})

    # vendor identity
    iname, iid = first(inv, "vendor_name"), first(inv, "vendor_id")
    if po:
        pn, pi = first(po["facts"], "vendor_name"), first(po["facts"], "vendor_id")
        if iname and pn and not names_match(iname["value"], pn["value"]):
            conflicts.append(_c("VENDOR_MISMATCH", iname, pn, "HIGH", f"Invoice vendor '{iname['value']}' differs from purchase order vendor '{pn['value']}'"))
        if iid and pi and norm_id(iid["value"]) != norm_id(pi["value"]):
            conflicts.append(_c("VENDOR_ID_MISMATCH", iid, pi, "HIGH", f"Invoice vendor ID {iid['value']} differs from purchase order vendor ID {pi['value']}"))
    rec = case.vendor_record
    if rec:
        rn, ri = first(rec["facts"], "vendor_name"), first(rec["facts"], "vendor_id")
        if case.vendor_match_by == "id" and iname and rn and not names_match(iname["value"], rn["value"]):
            conflicts.append(_c("VENDOR_MISMATCH", iname, rn, "HIGH", f"Vendor ID {iid['value']} is registered to '{rn['value']}', but the invoice names '{iname['value']}'"))
        if case.vendor_match_by == "name" and iid and ri and norm_id(iid["value"]) != norm_id(ri["value"]):
            conflicts.append(_c("VENDOR_ID_MISMATCH", iid, ri, "HIGH", f"Vendor '{rn['value']}' is registered under ID {ri['value']}, but the invoice shows {iid['value']}"))

    # purchase order references
    for other_set, label in ((case.receipts, "receipt"),):
        for b in other_set:
            for f in b["facts"].get("po_number", []):
                if case.po_refs and norm_id(f["value"]) not in {norm_id(r) for r in case.po_refs}:
                    conflicts.append(_c("PO_MISMATCH", inv["po_number"][0], f, "MEDIUM", f"Invoice cites {inv['po_number'][0]['value']} but the {label} cites {f['value']}"))
    pos = inv.get("po_number", [])
    if len({norm_id(f["value"]) for f in pos}) > 1:
        conflicts.append(_c("PO_MISMATCH", pos[0], pos[1], "MEDIUM", f"The invoice cites different purchase orders: {pos[0]['value']} and {pos[1]['value']}"))

    # dates
    idt, ddt = first(inv, "invoice_date"), first(inv, "due_date")
    if idt and ddt and ISO.match(idt["value"]) and ISO.match(ddt["value"]) and ddt["value"] < idt["value"]:
        conflicts.append(_c("DATE_CONFLICT", idt, ddt, "MEDIUM", f"Due date {ddt['value']} is earlier than invoice date {idt['value']}"))

    # approvals
    states = {approval_state(f["value"]): f for f in case.approvals}
    if "approved" in states and "rejected" in states:
        conflicts.append(_c("APPROVAL_CONFLICT", states["approved"], states["rejected"], "HIGH", "One record approves this purchase while another rejects it"))
    elif "approved" in states and "pending" in states:
        notes.append({"kind": "POSSIBLY_OUTDATED", "message": "One approval record says pending while another says approved; the pending record may be outdated."})

    # payment details
    ipay = first(inv, "payment_details")
    if ipay:
        ia_acc = account_numbers(ipay["value"])
        for src, label in ((rec["facts"] if rec else None, "vendor master"), (po["facts"] if po else None, "purchase order")):
            ref = first(src, "payment_details") if src else None
            if ref:
                ra = account_numbers(ref["value"])
                if ia_acc and ra and ia_acc.isdisjoint(ra):
                    conflicts.append(_c("PAYMENT_MISMATCH", ipay, ref, "HIGH", f"Invoice bank details differ from the {label}: possible payment redirection"))

    # superseded PO records
    for old in case.superseded_pos:
        o, n = first(old["facts"], "po_amount"), first(po["facts"], "po_amount")
        if o and n and o["value"] != n["value"]:
            notes.append({"kind": "SUPERSEDED_RECORD", "message": f"Older PO record (document #{old['doc_id']}) shows {o['value']}; the newer upload (document #{po['doc_id']}) shows {n['value']}. The newer record was used."})

    # contradictory policy statements
    seen: dict[str, object] = {}
    for p in case.policies:
        if p.rule_type in seen and seen[p.rule_type].params != p.params:
            a = {"fact_id": f"POLICY-{seen[p.rule_type].id}", "document_id": 0, "filename": "policy store", "fact_type": "policy", "value": f"{seen[p.rule_type].key} {seen[p.rule_type].params}", "source_ref": "policies"}
            b = {"fact_id": f"POLICY-{p.id}", "document_id": 0, "filename": "policy store", "fact_type": "policy", "value": f"{p.key} {p.params}", "source_ref": "policies"}
            conflicts.append(_c("POLICY_CONFLICT", a, b, "MEDIUM", f"Two enabled policies of type {p.rule_type} have different parameters"))
        seen.setdefault(p.rule_type, p)
    return conflicts, notes
