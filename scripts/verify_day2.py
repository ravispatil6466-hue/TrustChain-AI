r"""End-to-end check of the Day 2 pipeline against a RUNNING backend. Uploads data/demo/*, analyses each invoice
and compares the real outcomes with the expected ones (expectations are only an oracle; they produce nothing).
Usage:  backend\.venv\Scripts\python.exe scripts\verify_day2.py [http://localhost:8000]"""
import sys
from pathlib import Path

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
DEMO = Path(__file__).resolve().parents[1] / "data" / "demo"
CRED = {"username": "demo_admin", "password": "DemoPass123"}
ORDER = ["vendor_master.csv", "PO-7788.txt", "PO-7790.txt", "PO-7791.txt", "GRN-7788.txt",
         "INV-2026-001.txt", "INV-2026-101.txt", "INV-2026-101-dup.txt", "INV-2026-103.txt", "INV-2026-104.txt"]
EXPECT = {"INV-2026-101.txt": "APPROVE", "INV-2026-001.txt": "REVIEW", "INV-2026-103.txt": "REJECT",
          "INV-2026-101-dup.txt": "REJECT", "INV-2026-104.txt": "REVIEW"}

c = httpx.Client(base_url=BASE, timeout=60)
c.post("/api/auth/register", json=CRED)  # 409 if it already exists: fine
tok = c.post("/api/auth/login", json=CRED).raise_for_status().json()["access_token"]
c.headers["Authorization"] = f"Bearer {tok}"
ids = {}
existing = {d["filename"]: d["id"] for d in c.get("/api/documents", params={"page_size": 100}).json()["items"]}
for name in ORDER:
    if name in existing:
        ids[name] = existing[name]
        print(f"  already uploaded  {name}")
        continue
    r = c.post("/api/documents/upload", files={"file": (name, (DEMO / name).read_bytes())})
    r.raise_for_status()
    d = r.json()
    ids[name] = d["id"]
    print(f"  uploaded {name:22} -> #{d['id']} {d['doc_type']:15} {d['fact_count']} facts")
print()
bad = 0
for name, want in EXPECT.items():
    d = c.post("/api/decisions/analyze", json={"invoice_document_id": ids[name]}).raise_for_status().json()
    ok = d["decision"] == want
    bad += not ok
    print(f"{'OK  ' if ok else 'FAIL'} {name:22} {d['decision_id']} {d['decision']:7} risk={d['risk_level']:6} conf={d['confidence']:.2f} "
          f"ai={d['ai']['status']:11} codes={','.join(d['reason_codes']) or '-'}")
print(f"\nretrieval mode: {d['retrieval']['mode']} ({d['retrieval']['fallback_reason'] or 'no fallback'})")
print("ALL DAY 2 SCENARIOS MATCH" if not bad else f"{bad} SCENARIO(S) DID NOT MATCH")
sys.exit(1 if bad else 0)
