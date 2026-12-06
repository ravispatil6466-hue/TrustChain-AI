from app.core.database import SessionLocal
from app.models import Decision
from app.services import audit_service as audit
from tests.conftest import make_user
from tests.helpers import (approved_decision, reject_decision, review_decision, role_user, verify)


def ev(client, h, did):
    return client.get(f"/api/audit/{did}", headers=h).json()["events"]


def test_roles_are_enforced_on_the_server(client, admin, analyst):
    d = review_decision(client, admin)
    base = f"/api/reviews/{d['decision_id']}"
    for method, path, body in (("get", "/api/reviews", None), ("post", base + "/approve", {}), ("post", base + "/reject", {}),
                               ("post", base + "/override", {"final_decision": "REJECT", "reason": "long enough reason"})):
        call = getattr(client, method)
        kw = {"json": body} if body is not None else {}
        assert call(path, **kw).status_code == 401
        assert call(path, headers=analyst, **kw).status_code == 403
    assert not any(e["event_type"].startswith("REVIEW_") for e in ev(client, admin, d["decision_id"]))


def test_queue_lists_only_pending_human_review(client, admin):
    rev = role_user(client, admin, "rev_a", "reviewer")
    review_decision(client, admin)
    approved_decision(client, admin) if False else None
    q = client.get("/api/reviews", headers=rev).json()
    assert q["total"] == 1 and q["items"][0]["decision"] == "REVIEW" and q["items"][0]["review_status"] == "PENDING"
    assert "AMOUNT_MISMATCH" in q["items"][0]["conflict_types"] and q["items"][0]["recommended_action"]
    assert client.get("/api/reviews?status=reviewed", headers=rev).json()["total"] == 0
    assert client.get("/api/reviews?status=bogus", headers=rev).status_code == 422


def test_reviewer_approves_and_everything_is_audited(client, admin):
    rev = role_user(client, admin, "rev_b", "reviewer")
    d = review_decision(client, admin)
    before = client.get(f"/api/decisions/{d['decision_id']}", headers=admin).json()
    r = client.post(f"/api/reviews/{d['decision_id']}/approve", headers=rev, json={"reason": "Vendor confirmed revised price by phone"})
    assert r.status_code == 200
    assert r.json()["final_decision"] == "APPROVE" and r.json()["action"] == "APPROVE" and r.json()["reviewer"] == "rev_b"
    e = ev(client, admin, d["decision_id"])[-1]
    assert e["event_type"] == "REVIEW_APPROVED" and e["actor"] == "rev_b"
    assert e["data"]["system_decision"] == "REVIEW" and e["data"]["final_decision"] == "APPROVE" and e["data"]["overrides_system"] is False
    assert client.get("/api/reviews", headers=rev).json()["total"] == 0
    done = client.get("/api/reviews?status=reviewed", headers=rev).json()
    assert done["total"] == 1 and done["items"][0]["review"]["final_decision"] == "APPROVE"
    after = client.get(f"/api/decisions/{d['decision_id']}", headers=admin).json()
    assert after["review_status"] == "REVIEWED" and after["review"]["action"] == "APPROVE"
    strip = lambda x: {k: v for k, v in x.items() if k not in ("review", "review_status")}
    assert strip(before) == strip(after)  # the historical decision was not modified
    assert client.get("/api/dashboard/summary", headers=admin).json()["pending_reviews"] == 0
    assert verify(client, admin)["valid"]


def test_a_decision_can_only_be_reviewed_once(client, admin):
    rev = role_user(client, admin, "rev_c", "reviewer")
    d = review_decision(client, admin)
    assert client.post(f"/api/reviews/{d['id']}/reject", headers=rev, json={}).status_code == 200
    for path, body in (("approve", {}), ("reject", {}), ("override", {"final_decision": "APPROVE", "reason": "second thoughts here"})):
        r = client.post(f"/api/reviews/{d['decision_id']}/{path}", headers=rev, json=body)
        assert r.status_code == 409 and r.json()["code"] == "already_reviewed"


def test_cannot_approve_a_system_rejection_without_override(client, admin):
    rev = role_user(client, admin, "rev_d", "reviewer")
    d = reject_decision(client, admin)
    assert d["decision"] == "REJECT" and d["human_review_required"]
    r = client.post(f"/api/reviews/{d['decision_id']}/approve", headers=rev, json={})
    assert r.status_code == 409 and r.json()["code"] == "use_override"
    assert client.post(f"/api/reviews/{d['decision_id']}/reject", headers=rev, json={}).status_code == 200  # confirming a rejection is fine


def test_override_requires_a_real_reason_and_records_the_conflict_with_policy(client, admin):
    rev = role_user(client, admin, "rev_e", "reviewer")
    d = reject_decision(client, admin)
    url = f"/api/reviews/{d['decision_id']}/override"
    assert client.post(url, headers=rev, json={"final_decision": "APPROVE"}).status_code == 422
    assert client.post(url, headers=rev, json={"final_decision": "APPROVE", "reason": ""}).json()["code"] == "reason_required"
    assert client.post(url, headers=rev, json={"final_decision": "APPROVE", "reason": "ok ok"}).json()["code"] == "reason_required"
    assert client.post(url, headers=rev, json={"final_decision": "REJECT", "reason": "same as the system decision"}).json()["code"] == "not_an_override"
    assert client.post(url, headers=rev, json={"final_decision": "MAYBE", "reason": "long enough reason text"}).status_code == 422
    assert ev(client, admin, d["decision_id"])[-1]["event_type"] == "DECISION_CREATED"  # failed attempts leave no trace
    ok = client.post(url, headers=rev, json={"final_decision": "APPROVE", "reason": "Vendor onboarding completed yesterday; registry not yet updated"})
    assert ok.status_code == 200 and ok.json()["action"] == "OVERRIDE" and ok.json()["system_decision"] == "REJECT"
    e = ev(client, admin, d["decision_id"])[-1]
    assert e["event_type"] == "REVIEW_OVERRIDDEN" and e["data"]["overrides_system"] is True
    assert "vendor_registered" in e["data"]["mandatory_policy_failures"] and "onboarding" in e["data"]["reason"]


def test_override_of_an_auto_approved_decision_and_no_plain_review_for_it(client, admin):
    rev = role_user(client, admin, "rev_f", "reviewer")
    d = approved_decision(client, admin)
    assert d["decision"] == "APPROVE" and not d["human_review_required"]
    assert client.get("/api/reviews", headers=rev).json()["total"] == 0
    assert client.post(f"/api/reviews/{d['decision_id']}/approve", headers=rev, json={}).status_code == 409
    assert client.post(f"/api/reviews/{d['decision_id']}/reject", headers=rev, json={}).json()["code"] == "use_override"
    ok = client.post(f"/api/reviews/{d['decision_id']}/override", headers=rev, json={"final_decision": "REJECT", "reason": "Delivery was short; goods refused"})
    assert ok.status_code == 200


def test_unknown_decision_review_is_404(client, admin):
    rev = role_user(client, admin, "rev_g", "reviewer")
    assert client.post("/api/reviews/DEC-9999/approve", headers=rev, json={}).status_code == 404
    assert client.post("/api/reviews/abc/reject", headers=rev, json={}).status_code == 404


# ---------------- outcomes ----------------
def test_outcome_compares_prediction_with_reality_without_touching_the_decision(client, admin):
    rev = role_user(client, admin, "rev_h", "reviewer")
    d = review_decision(client, admin)  # predicted REVIEW => flagged
    with SessionLocal() as db:
        before = db.query(Decision).filter_by(decision_id=d["decision_id"]).one().payload
    r = client.post("/api/outcomes", headers=rev, json={"decision_id": d["decision_id"], "outcome_type": "FRAUD_DETECTED", "notes": "Vendor invoice was inflated"})
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["comparison"] == {"predicted_decision": "REVIEW", "predicted_positive": True, "actual_problem": True, "correct": True, "result": "true_positive"}
    assert j["recorded_by"] == "rev_h" and j["confidence_shown"] == d["confidence"]
    with SessionLocal() as db:
        assert db.query(Decision).filter_by(decision_id=d["decision_id"]).one().payload == before
    last = ev(client, admin, d["decision_id"])[-1]
    assert last["event_type"] == "OUTCOME_RECORDED" and last["data"]["result"] == "true_positive"
    assert client.get(f"/api/decisions/{d['decision_id']}", headers=admin).json()["outcome"]["outcome_type"] == "FRAUD_DETECTED"
    assert verify(client, admin)["valid"]


def test_outcome_classification_matrix(client, admin):
    rev = role_user(client, admin, "rev_i", "reviewer")
    flagged, approved = review_decision(client, admin), approved_decision(client, admin)
    out = lambda d, t: client.post("/api/outcomes", headers=rev, json={"decision_id": d["decision_id"], "outcome_type": t})
    assert out(approved, "FALSE_POSITIVE").json()["code"] == "inconsistent_outcome"  # it was not flagged
    assert out(flagged, "FALSE_NEGATIVE").json()["code"] == "inconsistent_outcome"  # it was not approved
    a = out(approved, "FALSE_NEGATIVE").json()["comparison"]
    assert a["result"] == "false_negative" and a["correct"] is False
    f = out(flagged, "FALSE_POSITIVE").json()["comparison"]
    assert f["result"] == "false_positive" and f["correct"] is False


def test_outcome_true_negative_and_paid_after_flag(client, admin):
    rev = role_user(client, admin, "rev_j", "reviewer")
    approved = approved_decision(client, admin)
    assert client.post("/api/outcomes", headers=rev, json={"decision_id": approved["decision_id"], "outcome_type": "PAID_SUCCESSFULLY"}).json()["comparison"]["result"] == "true_negative"


def test_outcome_validation_permissions_and_duplicates(client, admin, analyst):
    rev = role_user(client, admin, "rev_k", "reviewer")
    d = review_decision(client, admin)
    body = {"decision_id": d["decision_id"], "outcome_type": "PAYMENT_REJECTED"}
    assert client.post("/api/outcomes", json=body).status_code == 401
    assert client.post("/api/outcomes", headers=analyst, json=body).status_code == 403
    assert client.post("/api/outcomes", headers=rev, json={**body, "outcome_type": "MADE_UP"}).status_code == 422
    assert client.post("/api/outcomes", headers=rev, json={**body, "decision_id": "DEC-9999"}).status_code == 404
    assert client.post("/api/outcomes", headers=rev, json={**body, "notes": "x" * 501}).status_code == 422
    assert client.post("/api/outcomes", headers=rev, json=body).status_code == 201
    assert client.post("/api/outcomes", headers=admin, json=body).json()["code"] == "outcome_exists"
    lst = client.get("/api/outcomes", headers=analyst).json()  # anyone signed in may read
    assert lst["total"] == 1 and lst["items"][0]["decision_id"] == d["decision_id"] and lst["items"][0]["correct"] is True
    assert client.get("/api/outcomes?correct=false", headers=admin).json()["total"] == 0
    assert client.get("/api/outcomes").status_code == 401


# ---------------- roles ----------------
def test_role_management(client, admin, analyst):
    users = client.get("/api/users", headers=admin).json()
    assert [u["role"] for u in users] == ["admin", "analyst"]
    assert client.get("/api/users", headers=analyst).status_code == 403
    uid = users[1]["id"]
    assert client.put(f"/api/users/{uid}/role", headers=analyst, json={"role": "admin"}).status_code == 403
    assert client.put(f"/api/users/{uid}/role", headers=admin, json={"role": "superuser"}).status_code == 422
    assert client.put("/api/users/999/role", headers=admin, json={"role": "reviewer"}).status_code == 404
    assert client.put(f"/api/users/{uid}/role", headers=admin, json={"role": "reviewer"}).json()["role"] == "reviewer"
    admin_id = users[0]["id"]
    assert client.put(f"/api/users/{admin_id}/role", headers=admin, json={"role": "analyst"}).json()["code"] == "last_admin"
    assert client.get("/api/auth/me", headers=analyst).json()["role"] == "reviewer"  # takes effect immediately, no re-login
