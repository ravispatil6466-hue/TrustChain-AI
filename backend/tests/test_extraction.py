import json

from app.engines.evidence_extractor import classify, extract_facts, parse_amount, parse_date
from app.services.text_extraction import parse_document
from tests.conftest import INVOICE


def by_type(facts):
    return {f.fact_type: f for f in facts}


def test_indian_amount_and_dates():
    assert parse_amount("₹8,00,000") == ("800000.00", "INR")
    assert parse_amount("Rs. 1,22,033.90") == ("122033.90", "INR")
    assert parse_amount("n/a") is None
    assert parse_date("05-01-2026") == "2026-01-05"
    assert parse_date("04/02/2026") == "2026-02-04"
    assert parse_date("12 March 2026") == "2026-03-12"
    assert parse_date("soon") is None


def test_label_classification():
    assert classify("PO Amount") == "po_amount"
    assert classify("Purchase Order Number") == "po_number"
    assert classify("Vendor ID") == "vendor_id"
    assert classify("Vendor Bank Account") == "payment_details"
    assert classify("Approved By") == "approved_by"
    assert classify("Shipping Method") is None


def test_text_invoice_extraction_with_provenance():
    parsed = parse_document(INVOICE.encode(), ".txt")
    f = by_type(extract_facts(parsed.units))
    assert f["vendor_name"].value == "Acme Industrial Supplies Pvt Ltd" and f["vendor_name"].source_ref == "line 2"
    assert f["vendor_id"].value == "VND-1001"
    assert f["invoice_id"].value == "INV-2026-001"
    assert f["invoice_amount"].value == "800000.00" and f["invoice_amount"].currency == "INR"
    assert f["po_amount"].value == "800000.00" and f["po_number"].value == "PO-7788"
    assert f["tax_amount"].value == "122033.90"
    assert f["invoice_date"].value == "2026-01-05" and f["due_date"].value == "2026-02-04"
    assert f["approval_status"].value == "Pending" and f["approved_by"].value == "Rahul Sharma"
    assert all(x.method == "label_regex" and x.confidence == 0.85 for x in f.values())


def test_json_and_csv_structured_extraction():
    data = {"invoice": {"id": "inv-9", "amount": 50000, "date": "2026-03-01"},
            "vendor": {"name": "Beta Ltd", "id": "v-2"}, "purchase_order": {"number": "po-5", "amount": "50,000"}}
    f = by_type(extract_facts(parse_document(json.dumps(data).encode(), ".json").units))
    assert f["invoice_id"].value == "INV-9" and f["invoice_id"].source_ref == "json:$.invoice.id"
    assert f["invoice_amount"].value == "50000.00" and f["po_amount"].value == "50000.00"
    assert f["vendor_name"].value == "Beta Ltd" and f["invoice_amount"].confidence == 0.95
    csv_bytes = b"Invoice Number,Vendor Name,Invoice Amount\nINV-1,Gamma,\"1,000\"\nINV-2,Delta,2000\n"
    facts = extract_facts(parse_document(csv_bytes, ".csv").units)
    refs = {(x.fact_type, x.source_ref): x.value for x in facts}
    assert refs[("invoice_id", "record 2")] == "INV-2" and refs[("invoice_amount", "record 1")] == "1000.00"


def test_unparseable_amount_gets_low_confidence_and_is_kept_raw():
    parsed = parse_document(b"Invoice Amount: to be confirmed\n", ".txt")
    (fact,) = extract_facts(parsed.units)
    assert fact.value == "to be confirmed" and fact.confidence == 0.60
