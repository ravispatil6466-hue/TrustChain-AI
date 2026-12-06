"""Synthetic procurement documents and a stub of the Gemini network boundary (test double only)."""
import json
from types import SimpleNamespace

from tests.conftest import upload

MASTER_CSV = ("Vendor ID,Vendor Name,Status,Bank Account\n"
              "VND-1001,Acme Industrial Supplies Pvt Ltd,Active,50100123456789\n"
              "VND-2002,Bright Tools LLP,Active,60200987654321\n"
              "VND-3003,Old Fasteners Ltd,Inactive,70300111222333\n")
ACME = "Acme Industrial Supplies Pvt Ltd"


def inv_text(no="INV-100", vendor=ACME, vid="VND-1001", amount="3,50,000", po="PO-7790", bank="HDFC 50100123456789",
             date="05-01-2026", due="04/02/2026", extra=""):
    lines = ["TAX INVOICE", f"Vendor Name: {vendor}", f"Vendor ID: {vid}", f"Invoice Number: {no}", f"Invoice Date: {date}", f"Due Date: {due}"]
    if po:
        lines.append(f"Purchase Order: {po}")
    lines += [f"Invoice Amount: ₹{amount}", f"Bank Account: {bank}"]
    return "\n".join(lines) + "\n" + extra


def po_text(po="PO-7790", vendor=ACME, vid="VND-1001", amount="3,50,000", approval="Approved", extra=""):
    lines = ["PURCHASE ORDER", f"Purchase Order Number: {po}", f"Vendor Name: {vendor}", f"Vendor ID: {vid}"]
    if amount:
        lines.append(f"PO Amount: ₹{amount}")
    if approval:
        lines += [f"Approval Status: {approval}", "Approved By: Meera Nair"]
    return "\n".join(lines) + "\n" + extra


def grn_text(po="PO-7790"):
    return f"GOODS RECEIPT NOTE\nPurchase Order: {po}\nReceipt Status: Received in full\n"


def put(client, h, name, content, **kw):
    r = upload(client, h, name, content, "text/plain")
    assert r.status_code == 201, r.text
    return r.json()


def master(client, h):
    return put(client, h, "vendor_master.csv", MASTER_CSV)


def analyze(client, h, doc_id, use_ai=False):
    r = client.post("/api/decisions/analyze", headers=h, json={"invoice_document_id": doc_id, "use_ai": use_ai})
    assert r.status_code == 201, r.text
    return r.json()


def types(d):
    return {c["conflict_type"] for c in d["conflicting_evidence"]}


def missing_items(d):
    return {m["item"] for m in d["missing_evidence"]}


def policy(d, key):
    return next(p for p in d["policy_results"] if p["key"] == key)


class TransientError(Exception):
    def __init__(self, code):
        super().__init__(f"{code} UNAVAILABLE. This model is currently experiencing high demand.")
        self.code = code


class StubGemini:
    """Stands in for google.genai.Client at the network boundary so failure/success paths can be tested offline."""

    def __init__(self):
        self.models = self
        self.fail_embed = False
        self.embed_calls = 0
        self.gen_payload = None
        self.gen_text = None
        self.gen_error = None
        self.gen_fail_times = 0
        self.gen_calls = 0

    def embed_content(self, model, contents, config=None):
        from app.services.rag import local_embed
        self.embed_calls += 1
        if self.fail_embed:
            raise RuntimeError("503 service unavailable")
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[float(x) for x in local_embed(t)[:128]]) for t in contents])

    def generate_content(self, model, contents, config=None):
        self.gen_calls += 1
        if self.gen_fail_times > 0:
            self.gen_fail_times -= 1
            raise TransientError(503)
        if self.gen_error:
            raise self.gen_error
        text = self.gen_text if self.gen_text is not None else json.dumps(self.gen_payload)
        return SimpleNamespace(parsed=None, text=text, usage_metadata=SimpleNamespace(
            prompt_token_count=1000, candidates_token_count=200, thoughts_token_count=0))


def install_stub():
    from app.services.gemini_client import GeminiService, set_gemini
    stub = StubGemini()
    set_gemini(GeminiService(client=stub))
    return stub


# ---------- Day 3 helpers ----------
def role_user(client, admin, username, role):
    from tests.conftest import make_user
    h = make_user(client, username)
    uid = client.get("/api/auth/me", headers=h).json()["id"]
    r = client.put(f"/api/users/{uid}/role", headers=admin, json={"role": role})
    assert r.status_code == 200, r.text
    return h


import itertools

_seq = itertools.count(1)


def master_once(client, h):
    r = upload(client, h, "vendor_master.csv", MASTER_CSV, "text/plain")
    assert r.status_code in (201, 409), r.text  # already uploaded earlier in the same test


def full_set(client, h, amount="3,50,000", po_amount=None, receipt=False, n=None, **inv_kw):
    n = n or next(_seq)
    po = f"PO-{7000 + n}"
    master_once(client, h)
    put(client, h, f"po_{n}.txt", po_text(po=po, amount=po_amount or amount))
    if receipt:
        put(client, h, f"grn_{n}.txt", grn_text(po))
    return put(client, h, f"invoice_{n}.txt", inv_text(no=f"INV-{n}", po=po, amount=amount, **inv_kw))


def approved_decision(client, h):
    return analyze(client, h, full_set(client, h)["id"])


def review_decision(client, h):  # amount mismatch -> REVIEW
    return analyze(client, h, full_set(client, h, amount="8,00,000", po_amount="7,20,000", receipt=True)["id"])


def reject_decision(client, h):  # unknown vendor -> REJECT, HIGH
    n = next(_seq)
    po = f"PO-{8000 + n}"
    master_once(client, h)
    put(client, h, f"po_x{n}.txt", po_text(po=po, vendor="Shadow Traders", vid="VND-9999"))
    return analyze(client, h, put(client, h, f"invoice_x{n}.txt", inv_text(no=f"INV-X{n}", po=po, vendor="Shadow Traders", vid="VND-9999"))["id"])


def sql(stmt, **params):
    from sqlalchemy import text
    from app.core.database import engine
    with engine.begin() as c:
        return c.execute(text(stmt), params)


def verify(client, h, **body):
    r = client.post("/api/audit/verify", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def issue_types(v):
    return {i["type"] for i in v["issues"]}


def seed_labelled(n_correct_by_conf: list[tuple[float, bool]]):
    """Insert decisions + outcomes directly (fast) for calibration maths; all are REVIEW predictions."""
    from app.core.database import SessionLocal
    from app.models import Decision, Outcome
    with SessionLocal() as db:
        base = db.query(Decision).count()
        for i, (conf, correct) in enumerate(n_correct_by_conf):
            d = Decision(decision_id=f"DEC-8{base + i:03d}", invoice_document_id=1, invoice_number=f"S-{i}", vendor_name="Seed", amount="1.00",
                         decision="REVIEW", risk_level="MEDIUM", risk_score=30, confidence=conf, human_review_required=True,
                         ai_status="SKIPPED", payload={"confidence_raw": conf}, created_by=1)
            db.add(d)
            db.flush()
            db.add(Outcome(decision_row_id=d.id, outcome_type="FRAUD_DETECTED" if correct else "PAID_SUCCESSFULLY",
                           actual_problem=correct, predicted_positive=True, correct=correct, notes="seed", recorded_by=1))
        db.commit()
