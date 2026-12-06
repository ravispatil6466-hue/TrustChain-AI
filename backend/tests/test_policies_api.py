import sqlite3
import tempfile

from sqlalchemy import create_engine

from app.core.migrate import add_missing_columns
from tests.conftest import make_user
from tests.helpers import analyze, grn_text, inv_text, master, po_text, policy, put, types


def test_default_policies_are_seeded_from_file(client, admin):
    ps = client.get("/api/policies", headers=admin).json()
    assert {p["rule_type"] for p in ps} == {"AMOUNT_TOLERANCE", "VENDOR_REGISTERED", "APPROVAL_REQUIRED", "RECEIPT_REQUIRED", "DUPLICATE_INVOICE", "MANDATORY_DOCUMENTS", "HIGH_RISK_REVIEW"}
    assert next(p for p in ps if p["key"] == "amount_tolerance")["params"] == {"tolerance_pct": 2.0}
    assert client.get("/api/policies").status_code == 401


def test_policy_crud_permissions_and_validation(client, admin, analyst):
    body = {"key": "tight_tolerance", "name": "Strict tolerance", "rule_type": "AMOUNT_TOLERANCE", "params": {"tolerance_pct": 0.5}, "severity": "HIGH", "on_fail": "REVIEW"}
    assert client.post("/api/policies", headers=analyst, json=body).status_code == 403
    r = client.post("/api/policies", headers=admin, json=body)
    assert r.status_code == 201 and r.json()["enabled"] is True
    assert client.post("/api/policies", headers=admin, json=body).status_code == 409
    assert client.post("/api/policies", headers=admin, json={**body, "key": "k2", "params": {"tolerance_pct": 500}}).status_code == 422
    assert client.post("/api/policies", headers=admin, json={**body, "key": "k3", "params": {"bogus": 1}}).status_code == 422
    assert client.post("/api/policies", headers=admin, json={**body, "key": "Bad Key!"}).status_code == 422
    assert client.post("/api/policies", headers=admin, json={**body, "key": "k4", "rule_type": "NOPE"}).status_code == 422
    pid = r.json()["id"]
    assert client.put(f"/api/policies/{pid}", headers=analyst, json={"enabled": False}).status_code == 403
    u = client.put(f"/api/policies/{pid}", headers=admin, json={"enabled": False, "severity": "LOW"}).json()
    assert u["enabled"] is False and u["severity"] == "LOW" and u["key"] == "tight_tolerance"
    assert client.put(f"/api/policies/{pid}", headers=admin, json={"params": {"tolerance_pct": "x"}}).status_code == 422
    assert client.put("/api/policies/9999", headers=admin, json={"enabled": False}).status_code == 404


def mismatch_invoice(client, h):
    master(client, h)
    put(client, h, "po.txt", po_text(amount="7,20,000"))
    put(client, h, "grn.txt", grn_text())
    return put(client, h, "invoice.txt", inv_text(amount="8,00,000"))


def test_policy_edit_changes_evaluation_without_code_changes(client, admin):
    inv = mismatch_invoice(client, admin)
    assert policy(analyze(client, admin, inv["id"]), "amount_tolerance")["status"] == "FAIL"
    pid = next(p["id"] for p in client.get("/api/policies", headers=admin).json() if p["key"] == "amount_tolerance")
    client.put(f"/api/policies/{pid}", headers=admin, json={"params": {"tolerance_pct": 15}})
    d = analyze(client, admin, inv["id"])
    assert policy(d, "amount_tolerance")["status"] == "PASS" and "AMOUNT_MISMATCH" in types(d)  # the conflict is still reported


def test_disabled_policy_is_not_evaluated(client, admin):
    inv = mismatch_invoice(client, admin)
    pid = next(p["id"] for p in client.get("/api/policies", headers=admin).json() if p["key"] == "amount_tolerance")
    client.put(f"/api/policies/{pid}", headers=admin, json={"enabled": False})
    assert "amount_tolerance" not in {p["key"] for p in analyze(client, admin, inv["id"])["policy_results"]}


def test_contradictory_policies_are_reported(client, admin):
    client.post("/api/policies", headers=admin, json={"key": "tol_loose", "name": "Loose tolerance", "rule_type": "AMOUNT_TOLERANCE", "params": {"tolerance_pct": 10}, "severity": "LOW"})
    d = analyze(client, admin, mismatch_invoice(client, admin)["id"])
    assert "POLICY_CONFLICT" in types(d)


def test_mandatory_documents_policy_blocks_approval(client, admin):
    put(client, admin, "po.txt", po_text())
    d = analyze(client, admin, put(client, admin, "invoice.txt", inv_text())["id"])
    p = policy(d, "mandatory_documents")
    assert p["status"] == "FAIL" and "VENDOR_MASTER" in p["message"] and d["decision"] != "APPROVE"


def test_old_database_is_upgraded_in_place():
    path = tempfile.mkdtemp() + "/old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE documents (id INTEGER PRIMARY KEY, filename TEXT)")
    con.execute("INSERT INTO documents (filename) VALUES ('legacy.txt')")
    con.commit(); con.close()
    eng = create_engine(f"sqlite:///{path}")
    assert add_missing_columns(eng) == ["documents.doc_type"]
    assert add_missing_columns(eng) == []  # idempotent
    with eng.connect() as c:
        assert c.exec_driver_sql("SELECT filename, doc_type FROM documents").fetchall() == [("legacy.txt", None)]
