r"""End-to-end check of Day 3 against a RUNNING backend (run scripts/verify_day2.py first or let this upload the demo files).
Covers: roles, review/override, outcomes, audit chain, evidence graph, calibration status and a tamper demonstration
(the tamper step edits the local SQLite file, then restores it).
Usage:  backend\.venv\Scripts\python.exe scripts\verify_day3.py [http://localhost:8000]"""
import json
import sqlite3
import sys
from pathlib import Path

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
ROOT = Path(__file__).resolve().parents[1]
DEMO, DB = ROOT / "data" / "demo", ROOT / "data" / "trustchain.db"
ADMIN = {"username": "demo_admin", "password": "DemoPass123"}
REVIEWER = {"username": "demo_reviewer", "password": "DemoPass123"}
FILES = ["vendor_master.csv", "PO-7788.txt", "PO-7791.txt", "GRN-7788.txt", "INV-2026-001.txt", "INV-2026-103.txt"]
bad = 0


def check(label, ok, detail=""):
    global bad
    bad += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {label}" + (f"  [{detail}]" if detail else ""))


def client(creds):
    c = httpx.Client(base_url=BASE, timeout=60)
    c.post("/api/auth/register", json=creds)
    c.headers["Authorization"] = "Bearer " + c.post("/api/auth/login", json=creds).raise_for_status().json()["access_token"]
    return c


admin = client(ADMIN)
rev = client(REVIEWER)
me = rev.get("/api/auth/me").json()
if me["role"] != "reviewer":
    admin.put(f"/api/users/{me['id']}/role", json={"role": "reviewer"}).raise_for_status()
check("reviewer account promoted by admin", rev.get("/api/auth/me").json()["role"] == "reviewer")
check("reviewer cannot change roles (403)", rev.put(f"/api/users/{me['id']}/role", json={"role": "admin"}).status_code == 403)

have = {d["filename"]: d["id"] for d in admin.get("/api/documents", params={"page_size": 100}).json()["items"]}
for f in FILES:
    if f not in have:
        have[f] = admin.post("/api/documents/upload", files={"file": (f, (DEMO / f).read_bytes())}).raise_for_status().json()["id"]
d1 = admin.post("/api/decisions/analyze", json={"invoice_document_id": have["INV-2026-001.txt"], "use_ai": False}).raise_for_status().json()
d2 = admin.post("/api/decisions/analyze", json={"invoice_document_id": have["INV-2026-103.txt"], "use_ai": False}).raise_for_status().json()
print(f"\nanalysed {d1['decision_id']} -> {d1['decision']}, {d2['decision_id']} -> {d2['decision']}\n")
check("analyst-level user cannot see the audit trail", httpx.get(BASE + "/api/audit").status_code == 401)

queue = rev.get("/api/reviews").json()
check("review queue shows both pending decisions", {d1["decision_id"], d2["decision_id"]} <= {i["decision_id"] for i in queue["items"]}, f"{queue['total']} pending")
r = rev.post(f"/api/reviews/{d2['decision_id']}/approve", json={})
check("approving a system REJECT is refused (override required)", r.status_code == 409 and r.json()["code"] == "use_override")
r = rev.post(f"/api/reviews/{d2['decision_id']}/override", json={"final_decision": "APPROVE", "reason": "short"})
check("override without a real reason is refused", r.status_code == 422)
r = rev.post(f"/api/reviews/{d1['decision_id']}/approve", json={"reason": "Vendor confirmed the revised price"})
check("reviewer approves the amount-mismatch decision", r.status_code == 200 and r.json()["final_decision"] == "APPROVE")
r = rev.post(f"/api/reviews/{d2['decision_id']}/override", json={"final_decision": "APPROVE", "reason": "Verbal onboarding confirmation from procurement head"})
check("reviewer overrides the REJECT with a reason", r.status_code == 200 and r.json()["action"] == "OVERRIDE")
check("second review of the same decision is refused", rev.post(f"/api/reviews/{d1['decision_id']}/reject", json={}).status_code == 409)

o1 = rev.post("/api/outcomes", json={"decision_id": d1["decision_id"], "outcome_type": "PAID_SUCCESSFULLY"}).json()
o2 = rev.post("/api/outcomes", json={"decision_id": d2["decision_id"], "outcome_type": "FRAUD_DETECTED", "notes": "Shadow Traders was fraudulent"}).json()
check("outcome 1: flagged but fine -> prediction wrong", o1["comparison"]["result"] == "false_positive")
check("outcome 2: flagged and fraud -> prediction right", o2["comparison"]["result"] == "true_positive")
check("recording an outcome did not change the decision", admin.get(f"/api/decisions/{d1['decision_id']}").json()["decision"] == d1["decision"])

v = rev.post("/api/audit/verify", json={}).json()
check("audit chain verifies", v["valid"], f"{v['events_checked']} events, head #{v['head_seq']}")
types = [e["event_type"] for e in admin.get("/api/audit", params={"page_size": 200}).json()["items"]]
check("every action is in the audit trail", {"DECISION_CREATED", "REVIEW_APPROVED", "REVIEW_OVERRIDDEN", "OUTCOME_RECORDED"} <= set(types))

g = admin.get("/api/evidence/graph", params={"decision_id": d1["decision_id"]}).json()
edge_types = set(g["stats"]["edge_types"])
print(f"      graph for {d1['decision_id']}: {g['stats']['nodes']} nodes, {g['stats']['edges']} edges, relations: {sorted(edge_types)}")
check("graph has all seven required relationships", {"SUPPORTS", "CONTRADICTS", "DERIVED_FROM", "BELONGS_TO", "VIOLATES", "APPROVES", "RESULTS_IN"} <= edge_types)

cal = admin.get("/api/analytics/calibration").json()
print(f"      calibration: {cal['status']} with {cal['n_outcomes']} outcome(s) (needs {cal['min_samples']}). {cal['learning_claim']}")
check("calibration is honest about insufficient data", cal["status"] != "CALIBRATED" or cal["active_calibration"] is not None)

if DB.exists():
    anchor = v["head_hash"]
    con = sqlite3.connect(DB)
    row = con.execute("SELECT id, seq, data FROM audit_events WHERE event_type = 'DECISION_CREATED' ORDER BY seq LIMIT 1").fetchone()
    fake = json.loads(row[2])
    fake["risk_level"] = "LOW" if fake.get("risk_level") != "LOW" else "HIGH"  # pretend the decision was low risk
    assert json.dumps(fake) != row[2]
    con.execute("UPDATE audit_events SET data = ? WHERE id = ?", (json.dumps(fake), row[0]))
    con.commit()
    broken = rev.post("/api/audit/verify", json={}).json()
    check(f"TAMPER DEMO: edited event #{row[1]} is detected", not broken["valid"] and any(i["type"] == "HASH_MISMATCH" and i["seq"] == row[1] for i in broken["issues"]),
          ", ".join(f"{i['type']}@#{i['seq']}" for i in broken["issues"]))
    check("TAMPER DEMO: the dashboard shows the broken chain", admin.get("/api/dashboard/summary").json()["audit_integrity"]["valid"] is False)
    con.execute("UPDATE audit_events SET data = ? WHERE id = ?", (row[2], row[0]))  # restore the exact original text
    con.commit()
    con.close()
    fixed = rev.post("/api/audit/verify", json={"expected_head_hash": anchor}).json()
    check("tamper reverted: chain valid again and matches the recorded head hash", fixed["valid"])
else:
    print("      (skipping tamper demo: database file not found next to the scripts folder)")

print("\nALL DAY 3 CHECKS PASSED" if not bad else f"\n{bad} CHECK(S) FAILED")
sys.exit(1 if bad else 0)
