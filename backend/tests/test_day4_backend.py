from datetime import datetime, timedelta, timezone

from tests.conftest import make_user
from tests.helpers import (StubGemini, analyze, approved_decision, full_set, inv_text, install_stub, master_once, po_text, put, reject_decision,
                           review_decision, role_user, seed_labelled, verify)


def analytics(client, h, **p):
    r = client.get("/api/dashboard/analytics", headers=h, params=p)
    assert r.status_code == 200, r.text
    return r.json()


def test_dashboard_summary_counts_conflicts_and_missing_evidence_from_real_decisions(client, admin):
    empty = client.get("/api/dashboard/summary", headers=admin).json()
    assert empty["conflicts_total"] == 0 and empty["missing_evidence_total"] == 0 and empty["decisions_total"] == 0
    d1, d2 = review_decision(client, admin), reject_decision(client, admin)
    s = client.get("/api/dashboard/summary", headers=admin).json()
    assert s["conflicts_total"] == len(d1["conflicting_evidence"]) + len(d2["conflicting_evidence"]) >= 1
    assert s["missing_evidence_total"] == len(d1["missing_evidence"]) + len(d2["missing_evidence"])
    assert s["decisions_with_conflicts"] == sum(1 for d in (d1, d2) if d["conflicting_evidence"])
    assert s["audit_integrity"]["valid"] is True and s["decisions_total"] == 2


def test_analytics_charts_match_stored_decisions(client, admin):
    approved, flagged, rejected = approved_decision(client, admin), review_decision(client, admin), reject_decision(client, admin)
    a = analytics(client, admin, days=7)
    assert a["days"] == 7 and len(a["decisions_over_time"]) == 7 and a["decisions_considered"] == 3
    today = datetime.now(timezone.utc).date().isoformat()
    last = a["decisions_over_time"][-1]
    assert last["date"] == today and last["APPROVE"] == 1 and last["REVIEW"] == 1 and last["REJECT"] == 1 and last["total"] == 3
    assert sum(r["total"] for r in a["decisions_over_time"][:-1]) == 0  # zero-filled earlier days
    assert {b["name"]: b["count"] for b in a["decision_breakdown"]} == {"APPROVE": 1, "REVIEW": 1, "REJECT": 1}
    assert {r["name"]: r["count"] for r in a["risk_distribution"]} == {"LOW": 1, "MEDIUM": 1, "HIGH": 1}
    cats = {c["name"]: c["count"] for c in a["conflict_categories"]}
    assert cats.get("AMOUNT_MISMATCH") == 1 and sum(cats.values()) == sum(len(d["conflicting_evidence"]) for d in (approved, flagged, rejected))
    assert {b["name"]: b["count"] for b in a["final_breakdown"]} == {"APPROVE": 1, "REJECT": 0, "AWAITING_REVIEW": 2}
    assert a["confidence_calibration"]["status"] == "INSUFFICIENT_DATA" and a["predicted_vs_actual"]["n"] == 0
    rev = role_user(client, admin, "dash_rev", "reviewer")
    client.post(f"/api/reviews/{flagged['decision_id']}/approve", headers=rev, json={})
    assert {b["name"]: b["count"] for b in analytics(client, admin)["final_breakdown"]} == {"APPROVE": 2, "REJECT": 0, "AWAITING_REVIEW": 1}


def test_analytics_predicted_vs_actual_and_calibration_bins(client, admin):
    seed_labelled([(0.9, True)] * 6 + [(0.9, False)] * 4)
    a = analytics(client, admin)
    assert a["predicted_vs_actual"]["matrix"] == {"tp": 6, "fp": 4, "fn": 0, "tn": 0} and a["predicted_vs_actual"]["n"] == 10
    assert a["predicted_vs_actual"]["by_prediction"][0] == {"predicted": "Flagged (REVIEW/REJECT)", "actual_problem": 6, "actual_fine": 4}
    cal = a["confidence_calibration"]
    assert cal["n_outcomes"] == 10 and cal["bins"][0]["accuracy"] == 0.6 and cal["brier"] is not None


def test_analytics_validation_and_auth(client, admin):
    assert client.get("/api/dashboard/analytics").status_code == 401
    assert client.get("/api/dashboard/analytics", headers=admin, params={"days": 3}).status_code == 422
    assert client.get("/api/dashboard/analytics", headers=admin, params={"days": 400}).status_code == 422
    a = analytics(client, admin)  # no data at all must still be a valid, empty payload
    assert a["decisions_over_time"] and all(r["total"] == 0 for r in a["decisions_over_time"]) and a["conflict_categories"] == []


def test_search_and_filters_on_lists(client, admin):
    full_set(client, admin, n=1)
    inv2 = put(client, admin, "special_invoice.txt", inv_text(no="INV-ZED9", po="PO-7001", vendor="Bright Tools LLP", vid="VND-2002", bank="AXIS 60200987654321"))
    docs = lambda **p: client.get("/api/documents", headers=admin, params=p).json()
    assert docs(q="special")["total"] == 1 and docs(q="SPECIAL")["total"] == 1 and docs(q="nothing-here")["total"] == 0
    assert docs(q="%")["total"] == 0  # wildcard characters are escaped, not interpreted
    assert docs(doc_type="invoice", q="special")["items"][0]["id"] == inv2["id"]
    ev = lambda **p: client.get("/api/evidence", headers=admin, params=p).json()
    assert ev(text="INV-ZED9")["total"] >= 1 and all("ZED9" in f["value"] for f in ev(text="inv-zed9", fact_type="invoice_id")["items"])
    assert ev(text="no-such-value")["total"] == 0
    d_ok = analyze(client, admin, inv2["id"])
    d_bad = reject_decision(client, admin)
    dec = lambda **p: client.get("/api/decisions", headers=admin, params=p).json()
    assert dec(q="zed9")["total"] == 1 and dec(q="Shadow")["total"] == 1 and dec(q=d_bad["decision_id"])["total"] == 1
    assert dec(review_status="pending")["total"] == sum(1 for d in (d_ok, d_bad) if d["human_review_required"])
    assert dec(review_status="not_required")["total"] == sum(1 for d in (d_ok, d_bad) if not d["human_review_required"])
    assert dec(decision="reject", q="shadow")["total"] == 1 and dec(decision="approve", q="shadow")["total"] == 0
    assert client.get("/api/decisions", headers=admin, params={"q": "x" * 101}).status_code == 422


def test_review_status_filter_after_review(client, admin):
    rev = role_user(client, admin, "filter_rev", "reviewer")
    d = review_decision(client, admin)
    client.post(f"/api/reviews/{d['decision_id']}/reject", headers=rev, json={})
    assert client.get("/api/decisions", headers=admin, params={"review_status": "REVIEWED"}).json()["total"] == 1
    assert client.get("/api/decisions", headers=admin, params={"review_status": "PENDING"}).json()["total"] == 0


# ---------------- password change ----------------
def test_change_password_flow_and_audit(client):
    h = make_user(client, "pw_user", "OldPassw0rd!")
    url = "/api/auth/change-password"
    assert client.post(url, json={"current_password": "x", "new_password": "NewPassw0rd!"}).status_code == 401
    bad = client.post(url, headers=h, json={"current_password": "WrongPassw0rd", "new_password": "NewPassw0rd!"})
    assert bad.status_code == 400 and bad.json()["code"] == "invalid_current_password"  # 400 so the UI does not treat it as an expired session
    assert client.post(url, headers=h, json={"current_password": "OldPassw0rd!", "new_password": "short"}).status_code == 422
    assert client.post(url, headers=h, json={"current_password": "OldPassw0rd!", "new_password": "OldPassw0rd!"}).json()["code"] == "password_unchanged"
    assert client.post(url, headers=h, json={"current_password": "OldPassw0rd!", "new_password": "x" * 80}).status_code == 422
    ok = client.post(url, headers=h, json={"current_password": "OldPassw0rd!", "new_password": "NewPassw0rd!"})
    assert ok.status_code == 204 and ok.content == b""
    assert client.post("/api/auth/login", json={"username": "pw_user", "password": "OldPassw0rd!"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "pw_user", "password": "NewPassw0rd!"}).status_code == 200
    from app.core.database import SessionLocal
    from app.models import AuditEvent
    with SessionLocal() as db:
        e = db.query(AuditEvent).filter_by(event_type="USER_PASSWORD_CHANGED").one()
        assert e.decision_id == "SYSTEM" and e.actor == "pw_user" and "password" not in str(e.data).lower().replace("user_password", "")
    assert verify(client, h)["valid"]  # pw_user is the first account, hence admin; the old token is still accepted


# ---------------- settings ----------------
def test_system_info_exposes_no_secrets(client, admin, analyst):
    r = client.get("/api/settings/system", headers=analyst)
    assert r.status_code == 200
    j = r.json()
    assert j["app_version"] == "0.4.0" and j["database"] == "sqlite" and j["retrieval"]["vector_backend"] in ("faiss", "numpy")
    assert j["gemini"]["configured"] is False and j["gemini"]["model"] == "gemini-4-hydrogen"
    assert j["limits"]["max_upload_mb"] == 1 and ".pdf" in j["limits"]["allowed_extensions"]
    assert j["policies"] == {"total": 7, "enabled": 7} and j["calibration"]["min_samples"] == 20
    text = r.text.lower()
    assert "secret" not in text.replace("secret_key", "") and "api_key" not in text and "test-secret" not in text
    assert client.get("/api/settings/system").status_code == 401


def test_gemini_connection_test_permissions_and_results(client, admin, analyst):
    assert client.post("/api/settings/gemini-test", headers=analyst).status_code == 403
    assert client.post("/api/settings/gemini-test").status_code == 401
    none = client.post("/api/settings/gemini-test", headers=admin).json()
    assert none["configured"] is False and none["ok"] is False and none["checks"] == [] and "GEMINI_API_KEY" in none["message"]
    stub = install_stub()
    stub.gen_payload = {"ok": True}
    good = client.post("/api/settings/gemini-test", headers=admin).json()
    assert good["configured"] and good["ok"] and [c["name"] for c in good["checks"]] == ["embedding", "structured generation"]
    assert all(c["ok"] and c["latency_ms"] >= 0 for c in good["checks"]) and good["checks"][1]["tokens"] == 1200
    stub.fail_embed = True
    stub.gen_error = RuntimeError("503 UNAVAILABLE high demand")
    bad = client.post("/api/settings/gemini-test", headers=admin).json()
    assert bad["ok"] is False and [c["ok"] for c in bad["checks"]] == [False, False] and "503" in bad["checks"][1]["error"]
