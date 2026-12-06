import pytest

from app.engines.case_builder import account_numbers, approval_state, names_match
from app.engines.decision_engine import decide, verify_ai
from app.engines.document_classifier import classify_document
from app.engines.risk_confidence import compute_confidence, compute_risk, risk_level


def test_name_and_account_matching():
    assert names_match("Acme Industrial Supplies Pvt Ltd", "ACME Industrial Supplies Private Limited")
    assert not names_match("Acme Industrial Supplies", "Shadow Traders")
    assert account_numbers("HDFC 5010 0123 456789") == {"50100123456789"}
    assert account_numbers("no digits") == set()


@pytest.mark.parametrize("text,state", [("Approved", "approved"), ("Not approved", "rejected"), ("Rejected", "rejected"), ("Pending", "pending"), ("Granted", "approved")])
def test_approval_states(text, state):
    assert approval_state(text) == state


def test_classifier():
    assert classify_document("x.txt", ["GOODS RECEIPT NOTE\nPurchase Order: PO-1"], {"po_number"}) == "RECEIPT"
    assert classify_document("m.csv", ["Vendor ID,Name"], {"vendor_status"}) == "VENDOR_MASTER"
    assert classify_document("a.txt", ["PURCHASE ORDER\nx: y"], {"po_number", "po_amount"}) == "PURCHASE_ORDER"
    assert classify_document("a.txt", ["TAX INVOICE"], {"invoice_id"}) == "INVOICE"
    assert classify_document("a.txt", ["hello"], set()) == "OTHER"


def test_risk_calculation_is_exact_and_explainable():
    pol = [{"status": "FAIL", "rule_type": "AMOUNT_TOLERANCE", "name": "Tol", "severity": "MEDIUM"},
           {"status": "FAIL", "rule_type": "HIGH_RISK_REVIEW", "name": "HR", "severity": "HIGH"},  # excluded: no circularity
           {"status": "PASS", "rule_type": "VENDOR_REGISTERED", "name": "V", "severity": "CRITICAL"}]
    conflicts = [{"conflict_type": "AMOUNT_MISMATCH", "severity": "HIGH"}]
    missing = [{"item": "RECEIPT", "blocking": True}, {"item": "X", "blocking": False}]
    r = compute_risk(pol, conflicts, missing, 800000)
    assert r["score"] == 15 + 20 + 10 + 4 + 5 and r["level"] == "MEDIUM"
    assert {p["source"] for p in r["breakdown"]} == {"policy", "conflict", "missing_evidence", "amount"}
    assert compute_risk([], [], [], 100)["score"] == 0
    assert compute_risk([{"status": "FAIL", "rule_type": "VENDOR_REGISTERED", "name": "V", "severity": "CRITICAL"}], [], [], None)["level"] == "HIGH"
    assert [risk_level(s) for s in (0, 24.9, 25, 54.9, 55, 100)] == ["LOW", "LOW", "MEDIUM", "MEDIUM", "HIGH", "HIGH"]
    assert compute_risk([], [{"conflict_type": "A", "severity": "HIGH"}] * 10, [], None)["score"] == 100  # capped


def test_confidence_calculation_is_exact():
    cov = {"required": 4, "present": 3}
    facts = [{"confidence": 0.8}, {"confidence": 1.0}]
    pol = [{"status": "PASS"}, {"status": "FAIL"}, {"status": "INSUFFICIENT_EVIDENCE"}, {"status": "NOT_APPLICABLE"}]
    c = compute_confidence(cov, facts, pol, ai_agrees=None)
    assert c["evidence_coverage"] == 0.75 and c["extraction_reliability"] == 0.9 and c["rule_determinacy"] == round(2 / 3, 4)
    assert c["value"] == round(0.45 * 0.75 + 0.30 * 0.9 + 0.25 * (2 / 3), 4)
    assert compute_confidence(cov, facts, pol, ai_agrees=False)["value"] == round(c["value"] - 0.10, 4)
    assert compute_confidence(cov, facts, pol, None, calibration_factor=0.5)["value"] == round(c["value"] * 0.5, 4)
    assert compute_confidence({"required": 0, "present": 0}, [], [], None)["value"] == 0.0


def test_decide_rules():
    ok = [{"status": "PASS", "mandatory": True, "on_fail": "REVIEW", "rule_type": "AMOUNT_TOLERANCE"}]
    assert decide(ok, [], [], "LOW")["decision"] == "APPROVE"
    assert decide(ok, [], [], "HIGH")["decision"] == "REVIEW"  # high risk is never auto-approved
    assert decide(ok, [{"conflict_type": "X", "severity": "LOW"}], [], "LOW")["decision"] == "APPROVE"
    assert decide(ok, [{"conflict_type": "X", "severity": "MEDIUM"}], [], "LOW")["decision"] == "REVIEW"
    unk = [{"status": "INSUFFICIENT_EVIDENCE", "mandatory": True, "on_fail": "REJECT", "rule_type": "VENDOR_REGISTERED"}]
    assert decide(unk, [], [], "LOW")["decision"] == "REVIEW"
    rej = [{"status": "FAIL", "mandatory": True, "on_fail": "REJECT", "rule_type": "DUPLICATE_INVOICE"}]
    d = decide(rej, [], [{"item": "RECEIPT", "blocking": True}], "HIGH")
    assert d["decision"] == "REJECT" and d["reason_codes"] == ["DUPLICATE_INVOICE", "MISSING_RECEIPT"]
    adv = [{"status": "FAIL", "mandatory": False, "on_fail": "REJECT", "rule_type": "DUPLICATE_INVOICE"}]
    assert decide(adv, [], [], "LOW")["decision"] == "APPROVE"  # advisory policies add risk but cannot force an outcome


def test_ai_cannot_override_mandatory_policies():
    ai = lambda d, c=(): {"recommended_decision": d, "cited_fact_ids": list(c)}
    v = verify_ai("REJECT", ai("APPROVE"), set())
    assert v["final_decision"] == "REJECT" and not v["passed"] and v["agrees"] is False
    assert verify_ai("REVIEW", ai("APPROVE"), set())["final_decision"] == "REVIEW"
    assert verify_ai("REVIEW", ai("REJECT"), set())["final_decision"] == "REVIEW"
    assert verify_ai("APPROVE", ai("REVIEW"), set())["final_decision"] == "REVIEW"
    assert verify_ai("APPROVE", ai("REJECT"), set())["final_decision"] == "REVIEW"
    v = verify_ai("APPROVE", ai("APPROVE", ["F1", "BAD"]), {"F1"})
    assert v["final_decision"] == "APPROVE" and v["invalid_citations"] == ["BAD"] and v["agrees"] is True
