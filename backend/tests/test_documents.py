import io
import json
from pathlib import Path

from tests.conftest import INVOICE, upload


def test_upload_txt_extracts_evidence(client, admin):
    r = upload(client, admin, "inv.txt", INVOICE, "text/plain")
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "PROCESSED" and d["fact_count"] == len(d["facts"]) >= 12
    fact = next(f for f in d["facts"] if f["fact_type"] == "invoice_amount")
    for key in ("fact_id", "value", "document_id", "source_ref", "method", "confidence", "created_at"):
        assert fact[key] not in (None, "")
    assert fact["document_id"] == d["id"] and fact["fact_id"].startswith("FACT-")


def test_invalid_extension_rejected(client, admin):
    assert upload(client, admin, "malware.exe", b"MZ....").status_code == 415
    assert upload(client, admin, "noext", "hello").status_code == 415


def test_content_must_match_extension(client, admin):
    assert upload(client, admin, "fake.pdf", "this is not a pdf").status_code == 415
    assert upload(client, admin, "fake.docx", "plain text").status_code == 415
    assert upload(client, admin, "bin.txt", b"abc\x00\x01def").status_code == 415


def test_empty_and_oversized_rejected(client, admin):
    assert upload(client, admin, "empty.txt", b"").status_code == 422
    assert upload(client, admin, "big.txt", b"a" * (1024 * 1024 + 10)).status_code == 413


def test_duplicate_detection_by_hash(client, admin):
    first = upload(client, admin, "a.txt", INVOICE).json()
    r = upload(client, admin, "renamed_copy.txt", INVOICE)
    assert r.status_code == 409
    assert r.json()["code"] == "duplicate_document" and r.json()["existing_document_id"] == first["id"]
    assert client.get("/api/documents", headers=admin).json()["total"] == 1


def test_path_traversal_filename_is_neutralised(client, admin):
    r = upload(client, admin, "../../etc/passwd.txt", "Invoice Number: INV-1\n")
    assert r.status_code == 201
    assert r.json()["filename"] == "passwd.txt"
    from app.core.config import get_settings
    stored = list(Path(get_settings().upload_dir).iterdir())
    assert len(stored) == 1 and stored[0].parent == Path(get_settings().upload_dir)


def test_corrupt_pdf_is_marked_failed(client, admin):
    r = upload(client, admin, "bad.pdf", b"%PDF-1.4 this is garbage")
    assert r.status_code == 201 and r.json()["status"] == "FAILED" and r.json()["fact_count"] == 0
    assert "PDF" in r.json()["status_message"]


def test_scanned_pdf_is_unsupported(client, admin):
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    r = upload(client, admin, "scan.pdf", buf.getvalue())
    assert r.status_code == 201 and r.json()["status"] == "UNSUPPORTED"
    assert "OCR" in r.json()["status_message"]


def test_docx_upload_with_table(client, admin):
    from docx import Document
    d = Document()
    d.add_paragraph("Vendor Name: Zeta Traders")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Invoice Number", "INV-DOCX-1"
    t.cell(1, 0).text, t.cell(1, 1).text = "Invoice Amount", "₹2,50,000"
    buf = io.BytesIO()
    d.save(buf)
    r = upload(client, admin, "inv.docx", buf.getvalue())
    assert r.status_code == 201, r.text
    facts = {f["fact_type"]: f for f in r.json()["facts"]}
    assert facts["vendor_name"]["source_ref"] == "paragraph 1"
    assert facts["invoice_amount"]["value"] == "250000.00" and facts["invoice_amount"]["source_ref"].startswith("table 1")


def test_json_csv_and_invalid_json(client, admin):
    ok = upload(client, admin, "inv.json", json.dumps({"invoice_id": "INV-J", "invoice_amount": 100}))
    assert ok.status_code == 201 and ok.json()["status"] == "PROCESSED" and ok.json()["fact_count"] == 2
    bad = upload(client, admin, "bad.json", "{not json")
    assert bad.status_code == 201 and bad.json()["status"] == "FAILED"
    csv_r = upload(client, admin, "inv.csv", "Invoice Number,Invoice Amount\nINV-C,500\n")
    assert csv_r.status_code == 201 and csv_r.json()["fact_count"] == 2


def test_list_pagination_filter_detail(client, admin):
    for i in range(3):
        upload(client, admin, f"d{i}.txt", f"Invoice Number: INV-{i}\n")
    upload(client, admin, "bad.pdf", b"%PDF-1.4 junk")
    page = client.get("/api/documents?page=1&page_size=2", headers=admin).json()
    assert page["total"] == 4 and len(page["items"]) == 2 and page["page_size"] == 2
    assert client.get("/api/documents?status=failed", headers=admin).json()["total"] == 1
    assert client.get("/api/documents?page_size=1000", headers=admin).status_code == 422
    doc_id = page["items"][0]["id"]
    assert client.get(f"/api/documents/{doc_id}", headers=admin).status_code == 200
    assert client.get("/api/documents/9999", headers=admin).status_code == 404


def test_delete_permissions_and_cleanup(client, admin, analyst):
    from app.core.config import get_settings
    doc = upload(client, admin, "x.txt", "Invoice Number: INV-X\n").json()
    assert client.delete(f"/api/documents/{doc['id']}", headers=analyst).status_code == 403
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 401
    own = upload(client, analyst, "y.txt", "Invoice Number: INV-Y\n").json()
    assert client.delete(f"/api/documents/{own['id']}", headers=analyst).status_code == 204
    assert client.delete(f"/api/documents/{doc['id']}", headers=admin).status_code == 204
    assert list(Path(get_settings().upload_dir).iterdir()) == []
    assert client.get("/api/evidence", headers=admin).json()["total"] == 0


def test_evidence_endpoints_and_dashboard_summary(client, admin):
    d = upload(client, admin, "inv.txt", INVOICE).json()
    upload(client, admin, "bad.pdf", b"%PDF-1.4 junk")
    ev = client.get(f"/api/evidence?document_id={d['id']}&fact_type=po_number", headers=admin).json()
    assert ev["total"] == 1 and ev["items"][0]["value"] == "PO-7788"
    one = client.get(f"/api/evidence/{ev['items'][0]['id']}", headers=admin)
    assert one.status_code == 200 and one.json()["fact_id"] == ev["items"][0]["fact_id"]
    assert client.get("/api/evidence/99999", headers=admin).status_code == 404
    s = client.get("/api/dashboard/summary", headers=admin).json()
    assert s["documents_total"] == 2 and s["documents_by_status"] == {"PROCESSED": 1, "FAILED": 1}
    assert s["facts_total"] == d["fact_count"] and s["facts_by_type"]["invoice_amount"] == 1
