"""Idempotently load the synthetic procurement demo into a running TrustChain API.

Usage: python scripts/load_demo.py [http://localhost:8000]
Optional env: TRUSTCHAIN_DEMO_USER (default demo_admin), TRUSTCHAIN_DEMO_PASSWORD
(default DemoPass123). Uses deterministic policy decisions (Gemini disabled).
"""
from __future__ import annotations
import os, sys
from pathlib import Path
import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data" / "demo"
USERNAME = os.getenv("TRUSTCHAIN_DEMO_USER", "demo_admin")
PASSWORD = os.getenv("TRUSTCHAIN_DEMO_PASSWORD", "DemoPass123")
FILES = ["vendor_master.csv", "PO-7788.txt", "PO-7790.txt", "PO-7791.txt", "GRN-7788.txt",
         "INV-2026-001.txt", "INV-2026-101.txt", "INV-2026-101-dup.txt", "INV-2026-103.txt", "INV-2026-104.txt"]
EXPECTED = {"INV-2026-101.txt": "APPROVE", "INV-2026-001.txt": "REVIEW", "INV-2026-103.txt": "REJECT",
            "INV-2026-101-dup.txt": "REJECT", "INV-2026-104.txt": "REVIEW"}

with httpx.Client(base_url=BASE, timeout=90) as client:
    health = client.get("/api/health")
    health.raise_for_status()
    reg = client.post("/api/auth/register", json={"username": USERNAME, "password": PASSWORD})
    if reg.status_code not in (201, 409):
        reg.raise_for_status()
    login = client.post("/api/auth/login", json={"username": USERNAME, "password": PASSWORD})
    login.raise_for_status()
    client.headers["Authorization"] = "Bearer " + login.json()["access_token"]

    existing_docs = {d["filename"]: d["id"] for d in client.get("/api/documents", params={"page_size": 100}).raise_for_status().json()["items"]}
    doc_ids: dict[str, int] = {}
    for name in FILES:
        if name in existing_docs:
            doc_ids[name] = existing_docs[name]
            print(f"EXISTS  {name}")
            continue
        response = client.post("/api/documents/upload", files={"file": (name, (DEMO / name).read_bytes())})
        response.raise_for_status()
        item = response.json()
        doc_ids[name] = item["id"]
        print(f"UPLOAD  {name}: {item['doc_type']} / {item['fact_count']} facts")

    existing_decisions = client.get("/api/decisions", params={"page_size": 100}).raise_for_status().json()["items"]
    by_doc = {d["invoice_document_id"]: d for d in existing_decisions}
    good = 0
    print("\nSCENARIO RESULTS (synthetic fixtures; Gemini disabled)")
    for name, expected in EXPECTED.items():
        doc_id = doc_ids[name]
        if doc_id in by_doc:
            actual = by_doc[doc_id]["decision"]
            decision_id = by_doc[doc_id]["decision_id"]
            print(f"REUSE   {name}: {actual} ({decision_id})")
        else:
            result = client.post("/api/decisions/analyze", json={"invoice_document_id": doc_id, "use_ai": False})
            result.raise_for_status()
            body = result.json()
            actual, decision_id = body["decision"], body["decision_id"]
            print(f"ANALYZE {name}: {actual} ({decision_id})")
        passed = actual == expected
        good += int(passed)
        print(f"        {'PASS' if passed else 'CHECK'} expected={expected} actual={actual}")
    audit = client.post("/api/audit/verify", json={}).raise_for_status().json()
    print(f"\nScenario agreement: {good}/{len(EXPECTED)} ({good / len(EXPECTED):.0%})")
    print(f"Audit chain: {'VALID' if audit['valid'] else 'INVALID'}; events checked={audit['events_checked']}")
    print("Open http://localhost:5173 (local) or http://localhost:8080 (Docker).")
    if not audit["valid"]:
        sys.exit(2)
