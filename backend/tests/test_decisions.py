import json

from tests.conftest import make_user, upload
from tests.helpers import (ACME, StubGemini, analyze, grn_text, install_stub, inv_text, master, missing_items, po_text,
                           policy, put, types)


def full_set(client, h, amount="3,50,000", po_amount=None, receipt=False, **inv_kw):
    master(client, h)
    put(client, h, "po.txt", po_text(amount=po_amount or amount))
    if receipt:
        put(client, h, "grn.txt", grn_text())
    return put(client, h, "invoice.txt", inv_text(amount=amount, **inv_kw))


def test_normal_invoice_is_approved(client, admin):
    inv = full_set(client, admin)
    d = analyze(client, admin, inv["id"])
    assert d["decision"] == "APPROVE" and d["risk_level"] == "LOW" and d["human_review_required"] is False
    assert d["conflicting_evidence"] == [] and d["missing_evidence"] == [] and d["reason_codes"] == []
    assert d["decision_id"].startswith("DEC-") and 0.9 < d["confidence"] <= 1
    assert d["recommended_action"] == "Proceed to payment"
    assert d["ai"]["status"] == "SKIPPED"
    statuses = {p["key"]: p["status"] for p in d["policy_results"]}
    assert statuses["amount_tolerance"] == "PASS" and statuses["vendor_registered"] == "PASS" and statuses["receipt_required"] == "NOT_APPLICABLE"


def test_complete_large_invoice_with_receipt_is_approved(client, admin):
    inv = full_set(client, admin, amount="8,00,000", receipt=True)
    d = analyze(client, admin, inv["id"])
    assert d["decision"] == "APPROVE" and d["risk_level"] == "LOW" and policy(d, "receipt_required")["status"] == "PASS"


def test_amount_mismatch_triggers_review(client, admin):
    inv = full_set(client, admin, amount="8,00,000", po_amount="7,20,000", receipt=True)
    d = analyze(client, admin, inv["id"])
    assert d["decision"] == "REVIEW" and d["human_review_required"] is True
    c = next(c for c in d["conflicting_evidence"] if c["conflict_type"] == "AMOUNT_MISMATCH")
    assert c["conflict_detected"] is True and c["severity"] == "HIGH" and "11.1%" in c["explanation"]
    assert c["evidence_a"]["value"] == "800000.00" and c["evidence_b"]["value"] == "720000.00"
    assert policy(d, "amount_tolerance")["status"] == "FAIL"
    assert "AMOUNT_MISMATCH" in d["reason_codes"] and "AMOUNT_OUT_OF_TOLERANCE" in d["reason_codes"]
    assert d["recommended_action"] == "Request a corrected purchase order or a corrected invoice"


def test_unknown_vendor_is_high_risk_rejection(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text(vendor="Shadow Traders", vid="VND-9999"))
    inv = put(client, admin, "invoice.txt", inv_text(vendor="Shadow Traders", vid="VND-9999"))
    d = analyze(client, admin, inv["id"])
    assert policy(d, "vendor_registered")["status"] == "FAIL"
    assert d["decision"] == "REJECT" and d["risk_level"] == "HIGH" and d["human_review_required"] is True
    assert "VENDOR_NOT_REGISTERED" in d["reason_codes"]


def test_inactive_vendor_fails_policy(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text(vendor="Old Fasteners Ltd", vid="VND-3003"))
    inv = put(client, admin, "invoice.txt", inv_text(vendor="Old Fasteners Ltd", vid="VND-3003", bank="UBI 70300111222333"))
    d = analyze(client, admin, inv["id"])
    p = policy(d, "vendor_registered")
    assert p["status"] == "FAIL" and "Inactive" in p["message"] and d["decision"] == "REJECT"


def test_duplicate_invoice_detected_only_on_the_later_document(client, admin):
    first = full_set(client, admin)
    second = put(client, admin, "invoice_again.txt", inv_text(date="06-01-2026"))  # same number, different file
    a, b = analyze(client, admin, first["id"]), analyze(client, admin, second["id"])
    assert a["decision"] == "APPROVE" and policy(a, "duplicate_invoice")["status"] == "PASS"
    assert b["decision"] == "REJECT" and policy(b, "duplicate_invoice")["status"] == "FAIL" and "DUPLICATE_INVOICE" in b["reason_codes"]
    assert f"#{first['id']}" in policy(b, "duplicate_invoice")["message"]


def test_missing_purchase_order_triggers_review_and_is_not_a_conflict(client, admin):
    master(client, admin)
    inv = put(client, admin, "invoice.txt", inv_text(po=None))
    d = analyze(client, admin, inv["id"])
    assert d["decision"] == "REVIEW" and "PURCHASE_ORDER" in missing_items(d)
    m = next(m for m in d["missing_evidence"] if m["item"] == "PURCHASE_ORDER")
    assert m["blocking"] and "three-way match" in m["reason"] and m["document_type"] == "PURCHASE_ORDER"
    assert d["conflicting_evidence"] == []  # absent value is not a contradiction
    assert any(n["kind"] == "NOT_COMPARED" for n in d["notes"])
    assert policy(d, "mandatory_documents")["status"] == "FAIL"
    assert d["recommended_action"] == "Obtain the purchase order before processing this invoice"


def test_cited_po_not_uploaded_is_missing_not_mismatch(client, admin):
    master(client, admin)
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text(po="PO-0000"))["id"])
    m = next(m for m in d["missing_evidence"] if m["item"] == "PURCHASE_ORDER")
    assert "PO-0000" in m["reason"] and d["conflicting_evidence"] == []


def test_missing_vendor_master_and_approval_and_receipt(client, admin):
    put(client, admin, "po.txt", po_text(amount="8,00,000", approval=None))
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text(amount="8,00,000"))["id"])
    assert {"VENDOR_VERIFICATION", "APPROVAL", "RECEIPT"} <= missing_items(d)
    assert d["decision"] == "REVIEW" and policy(d, "vendor_registered")["status"] == "INSUFFICIENT_EVIDENCE"
    assert d["evidence_coverage"]["present"] < d["evidence_coverage"]["required"]


def test_conflicting_vendor_details(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text(vendor=ACME, vid="VND-2002"))
    inv = put(client, admin, "invoice.txt", inv_text(vendor=ACME, vid="VND-2002"))  # VND-2002 belongs to Bright Tools
    d = analyze(client, admin, inv["id"])
    assert "VENDOR_MISMATCH" in types(d) and d["decision"] == "REVIEW"
    c = next(c for c in d["conflicting_evidence"] if c["conflict_type"] == "VENDOR_MISMATCH")
    assert "Bright Tools" in c["explanation"] and c["severity"] == "HIGH"


def test_vendor_differs_from_purchase_order(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text(vendor="Bright Tools LLP", vid="VND-2002"))
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text())["id"])
    assert {"VENDOR_MISMATCH", "VENDOR_ID_MISMATCH"} <= types(d)


def test_payment_redirection_detected(client, admin):
    inv = full_set(client, admin, bank="ICICI 99999999999999")
    d = analyze(client, admin, inv["id"])
    assert "PAYMENT_MISMATCH" in types(d) and d["decision"] == "REVIEW"
    assert "Verify the bank details" in d["recommended_action"]


def test_date_conflict(client, admin):
    inv = full_set(client, admin, date="05-03-2026", due="05-01-2026")
    assert "DATE_CONFLICT" in types(analyze(client, admin, inv["id"]))


def test_internal_inconsistency_and_po_reference_conflict(client, admin):
    inv = full_set(client, admin, extra="Invoice Amount: ₹4,00,000\nPurchase Order: PO-1234\n")
    t = types(analyze(client, admin, inv["id"]))
    assert {"INTERNAL_INCONSISTENCY", "PO_MISMATCH"} <= t


def test_approval_conflict_between_documents(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text())
    put(client, admin, "approval.txt", "APPROVAL RECORD\nPurchase Order: PO-7790\nApproval Status: Rejected\n")
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text())["id"])
    assert "APPROVAL_CONFLICT" in types(d) and d["decision"] == "REVIEW"
    assert policy(d, "approval_required")["status"] == "FAIL"


def test_outdated_po_record_is_a_note_not_a_conflict(client, admin):
    master(client, admin)
    put(client, admin, "po_old.txt", po_text(amount="9,00,000"))
    put(client, admin, "po_new.txt", po_text(amount="3,50,000", extra="Revision: 2\n"))  # newer upload supersedes
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text())["id"])
    assert "AMOUNT_MISMATCH" not in types(d) and d["decision"] == "APPROVE"
    assert any(n["kind"] == "SUPERSEDED_RECORD" for n in d["notes"])


def test_po_without_amount_is_missing_evidence_not_conflict(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text(amount=None))
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text())["id"])
    assert "PO_AMOUNT" in missing_items(d) and "AMOUNT_MISMATCH" not in types(d) and d["decision"] == "REVIEW"


def test_multiple_simultaneous_problems(client, admin):
    master(client, admin)
    first = put(client, admin, "inv_first.txt", inv_text(no="INV-555", vendor="Shadow Traders", vid="VND-9999", amount="8,00,000", po="PO-8888"))
    put(client, admin, "po.txt", po_text(po="PO-8888", vendor="Shadow Traders", vid="VND-9999", amount="6,00,000", approval=None))
    dup = put(client, admin, "inv_second.txt", inv_text(no="INV-555", vendor="Shadow Traders", vid="VND-9999", amount="8,00,000", po="PO-8888", bank="XYZ 11112222333344", date="09-01-2026"))
    d = analyze(client, admin, dup["id"])
    assert d["decision"] == "REJECT" and d["risk_level"] == "HIGH" and d["risk_score"] >= 80
    assert "AMOUNT_MISMATCH" in types(d)
    assert {"DUPLICATE_INVOICE", "VENDOR_NOT_REGISTERED"} <= set(d["reason_codes"])
    assert {"APPROVAL", "RECEIPT"} <= missing_items(d)
    assert len(d["risk_breakdown"]) >= 6 and first["id"] != dup["id"]


def test_provenance_and_citations(client, admin):
    inv = full_set(client, admin, amount="8,00,000", po_amount="7,20,000", receipt=True)
    d = analyze(client, admin, inv["id"])
    ev_ids = {e["fact_id"] for e in client.get("/api/evidence?page_size=200", headers=admin).json()["items"]}
    assert d["supporting_evidence"]
    for e in d["supporting_evidence"]:
        assert e["fact_id"] in ev_ids and e["citation"] and e["source_ref"] and e["document_id"] and 0 < e["confidence"] <= 1
    assert any(e["chunk_id"] and "lines" in e["citation"] for e in d["supporting_evidence"] if e["source_ref"].startswith("line"))
    for c in d["conflicting_evidence"]:
        assert c["evidence_a"]["fact_id"] in ev_ids and c["evidence_b"]["fact_id"] in ev_ids
    assert d["citations"] and {"citation_id", "filename", "source_ref", "text", "scores", "purpose"} <= set(d["citations"][0])
    assert d["retrieval"]["mode"] == "LOCAL_FALLBACK" and d["retrieval"]["fallback_reason"]
    assert {q["purpose"] for q in d["retrieval"]["queries"]} == {"purchase_order", "vendor_verification", "approval", "receipt", "duplicate_check"}
    ex = d["explanation"]
    assert {"summary", "supporting_evidence", "conflicting_evidence", "policies_evaluated", "missing_information", "confidence_factors", "next_steps"} <= set(ex)


def test_decision_endpoints_listing_and_lookup(client, admin):
    inv = full_set(client, admin, amount="8,00,000", po_amount="7,20,000", receipt=True)
    a = analyze(client, admin, inv["id"])
    b = analyze(client, admin, inv["id"])
    assert a["decision_id"] != b["decision_id"]
    lst = client.get("/api/decisions?page_size=1", headers=admin).json()
    assert lst["total"] == 2 and len(lst["items"]) == 1 and lst["items"][0]["decision"] == "REVIEW"
    assert client.get("/api/decisions?decision=APPROVE", headers=admin).json()["total"] == 0
    assert client.get("/api/decisions?risk_level=medium", headers=admin).json()["total"] == 2
    by_code = client.get(f"/api/decisions/{a['decision_id']}", headers=admin).json()
    by_id = client.get(f"/api/decisions/{a['id']}", headers=admin).json()
    assert by_code["decision_id"] == by_id["decision_id"] == a["decision_id"] and by_code["conflicting_evidence"]
    assert client.get("/api/decisions/DEC-9999", headers=admin).status_code == 404
    assert client.get("/api/decisions/conflicts", headers=admin).json()["total"] == 2
    s = client.get("/api/dashboard/summary", headers=admin).json()
    assert s["decisions_total"] == 2 and s["decisions_by_outcome"] == {"REVIEW": 2} and s["pending_reviews"] == 2


def test_analyze_validation_and_auth(client, admin):
    po = put(client, admin, "po.txt", po_text())
    assert client.post("/api/decisions/analyze", headers=admin, json={"invoice_document_id": po["id"]}).status_code == 422
    assert client.post("/api/decisions/analyze", headers=admin, json={"invoice_document_id": 999}).status_code == 404
    bad = upload(client, admin, "bad.pdf", b"%PDF-1.4 junk").json()
    assert client.post("/api/decisions/analyze", headers=admin, json={"invoice_document_id": bad["id"]}).status_code == 422
    assert client.post("/api/decisions/analyze", json={"invoice_document_id": 1}).status_code == 401
    assert client.post("/api/decisions/analyze", headers=admin, json={}).status_code == 422
    other = make_user(client, "someone_else")
    assert client.post("/api/decisions/analyze", headers=other, json={"invoice_document_id": put(client, admin, "i.txt", inv_text())["id"], "use_ai": False}).status_code == 201


def test_reclassify_then_analyze(client, admin):
    d = put(client, admin, "weird.txt", "Invoice Number: INV-9\nInvoice Amount: 500\nVendor Name: Acme\n")
    assert d["doc_type"] == "INVOICE"
    assert client.put(f"/api/documents/{d['id']}/type", headers=admin, json={"doc_type": "NOPE"}).status_code == 422
    assert client.put(f"/api/documents/{d['id']}/type", headers=admin, json={"doc_type": "RECEIPT"}).json()["doc_type"] == "RECEIPT"
    assert client.post("/api/decisions/analyze", headers=admin, json={"invoice_document_id": d["id"]}).status_code == 422


# ---------- Gemini integration paths (stub at the network boundary) ----------
def ai_payload(decision, cites=()):
    return {"recommended_decision": decision, "rationale": "Based on the supplied facts.", "cited_fact_ids": list(cites), "additional_concerns": ["Check delivery date"]}


def test_default_without_api_key_is_honestly_reported_as_unavailable(client, admin):
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["status"] == "UNAVAILABLE" and "GEMINI_API_KEY" in d["ai"]["reason"] and d["decision"] == "APPROVE"


def test_gemini_failure_does_not_change_the_decision(client, admin):
    stub = install_stub()
    stub.gen_error = RuntimeError("503 backend overloaded")
    inv = full_set(client, admin, amount="8,00,000", po_amount="7,20,000", receipt=True)
    base = analyze(client, admin, inv["id"], use_ai=False)
    d = analyze(client, admin, inv["id"], use_ai=True)
    assert d["ai"]["status"] == "FAILED" and "503" in d["ai"]["reason"]
    assert d["decision"] == base["decision"] and d["reason_codes"] == base["reason_codes"] and d["confidence"] == base["confidence"]


def test_gemini_invalid_output_is_rejected(client, admin):
    stub = install_stub()
    stub.gen_text = "this is not json"
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["status"] == "FAILED" and "schema validation" in d["ai"]["reason"] and d["decision"] == "APPROVE"


def test_gemini_success_records_usage_and_cost_and_agreement(client, admin):
    stub = install_stub()
    inv = full_set(client, admin)
    stub.gen_payload = ai_payload("APPROVE", ["FACT-0003-001"])
    d = analyze(client, admin, inv["id"], use_ai=True)
    a = d["ai"]
    assert a["status"] == "USED" and a["usage"] == {"prompt_tokens": 1000, "output_tokens": 200, "cost_usd": 0.003}
    assert a["verification"]["agrees_with_rules"] is True and d["decision"] == "APPROVE"
    assert d["explanation"]["ai_rationale"] == "Based on the supplied facts."
    assert d["confidence_breakdown"]["ai_disagreement_penalty"] == 0


def test_ai_can_escalate_approve_to_review(client, admin):
    stub = install_stub()
    stub.gen_payload = ai_payload("REVIEW")
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["deterministic_decision"] == "APPROVE" and d["decision"] == "REVIEW" and "AI_ESCALATION" in d["reason_codes"]
    assert d["human_review_required"] is True and d["confidence_breakdown"]["ai_disagreement_penalty"] == 0.1
    assert any("AI_ESCALATION_ACCEPTED" in a for a in d["ai"]["verification"]["actions"])


def test_ai_cannot_relax_a_mandatory_policy_outcome(client, admin):
    stub = install_stub()
    master(client, admin)
    put(client, admin, "po.txt", po_text(vendor="Shadow Traders", vid="VND-9999"))
    inv = put(client, admin, "invoice.txt", inv_text(vendor="Shadow Traders", vid="VND-9999"))
    stub.gen_payload = ai_payload("APPROVE")
    d = analyze(client, admin, inv["id"], use_ai=True)
    assert d["decision"] == "REJECT" and d["ai"]["recommended_decision"] == "APPROVE"
    assert any("AI_RELAXATION_BLOCKED" in a for a in d["ai"]["verification"]["actions"]) and d["ai"]["verification"]["passed"] is False


def test_ai_hallucinated_citations_are_removed(client, admin):
    stub = install_stub()
    stub.gen_payload = ai_payload("APPROVE", ["FACT-9999-999"])
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["cited_fact_ids"] == [] and d["ai"]["verification"]["invalid_citations"] == ["FACT-9999-999"]


def test_api_key_never_leaks_in_error_messages(client, admin):
    from app.core.config import Settings
    from app.services.gemini_client import GeminiService, set_gemini
    key = "AIzaSyFAKEFAKEFAKEFAKEFAKEFAKE1234567"
    stub = StubGemini()
    stub.gen_error = RuntimeError(f"request failed for key={key}")
    set_gemini(GeminiService(settings=Settings(gemini_api_key=key), client=stub))
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["status"] == "FAILED" and key not in json.dumps(d) and "***" in d["ai"]["reason"]


def test_transient_503_is_retried_and_then_succeeds(client, admin):
    stub = install_stub()
    stub.gen_fail_times = 2  # two 503s, then success
    stub.gen_payload = ai_payload("APPROVE")
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["status"] == "USED" and stub.gen_calls == 3


def test_persistent_503_gives_up_after_retries_and_reports_failure(client, admin):
    stub = install_stub()
    stub.gen_fail_times = 99
    d = analyze(client, admin, full_set(client, admin)["id"], use_ai=True)
    assert d["ai"]["status"] == "FAILED" and "503" in d["ai"]["reason"] and stub.gen_calls == 3 and d["decision"] == "APPROVE"


def test_real_key_in_dotenv_never_reaches_tests():
    from app.core.config import get_settings
    assert get_settings().gemini_api_key == ""
