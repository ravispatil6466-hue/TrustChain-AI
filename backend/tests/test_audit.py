import hashlib
import json

import pytest

from app.services import audit_service as audit
from tests.conftest import make_user
from tests.helpers import (analyze, approved_decision, issue_types, reject_decision, review_decision, role_user, sql, verify)


def events(client, h, **params):
    return client.get("/api/audit", headers=h, params={"page_size": 200, **params}).json()


def test_decision_creates_a_linked_audit_event(client, admin):
    d = review_decision(client, admin)
    ev = client.get(f"/api/audit/{d['decision_id']}", headers=admin).json()
    assert ev["total"] == 1
    e = ev["events"][0]
    for k in ("event_id", "decision_id", "event_type", "actor", "timestamp", "data", "prev_hash", "hash", "seq"):
        assert e[k] not in (None, "")
    assert e["event_type"] == "DECISION_CREATED" and e["actor"] == "admin_user" and e["seq"] == 1
    assert e["prev_hash"] == audit.GENESIS and len(e["hash"]) == 64 and e["hash_ok"] is True
    assert e["data"]["decision"] == "REVIEW" and e["data"]["payload_sha256"]


def test_chain_links_and_verifies(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    all_ev = sorted(events(client, admin)["items"], key=lambda e: e["seq"])
    assert [e["seq"] for e in all_ev] == list(range(1, len(all_ev) + 1)) and len(all_ev) >= 2
    for prev, cur in zip(all_ev, all_ev[1:]):
        assert cur["prev_hash"] == prev["hash"]
    v = verify(client, admin)
    assert v["valid"] is True and v["issues"] == [] and v["events_checked"] == len(all_ev) and v["head_hash"] == all_ev[-1]["hash"]
    assert "tamper evidence" in v["trust_note"] and "not absolute immutability" in v["trust_note"]


def test_empty_chain_is_valid(client, admin):
    v = verify(client, admin)
    assert v["valid"] and v["events_checked"] == 0 and v["head_hash"] == audit.GENESIS


def test_canonical_serialisation_is_deterministic():
    a = {"b": 1, "a": {"y": [1, 2], "x": "é"}}
    b = {"a": {"x": "é", "y": [1, 2]}, "b": 1}
    assert audit.canonical(a) == audit.canonical(b) == '{"a":{"x":"é","y":[1,2]},"b":1}'
    h1 = audit.event_hash(1, "EVT-000001", "DEC-0001", "T", "u", 1, "2026-01-01T00:00:00.000000Z", a, audit.GENESIS)
    h2 = audit.event_hash(1, "EVT-000001", "DEC-0001", "T", "u", 1, "2026-01-01T00:00:00.000000Z", b, audit.GENESIS)
    assert h1 == h2 == hashlib.sha256(json.dumps({"seq": 1, "event_id": "EVT-000001", "decision_id": "DEC-0001", "event_type": "T", "actor": "u",
        "actor_id": 1, "timestamp": "2026-01-01T00:00:00.000000Z", "data": a, "prev_hash": audit.GENESIS}, sort_keys=True,
        separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    assert audit.event_hash(1, "EVT-000001", "DEC-0001", "T", "u", 1, "2026-01-01T00:00:00.000000Z", {"a": 2}, audit.GENESIS) != h1


def test_modified_event_is_detected_at_the_right_place(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    sql("UPDATE audit_events SET data = :d WHERE seq = 1", d=json.dumps({"decision": "APPROVE"}))
    v = verify(client, admin)
    assert v["valid"] is False and "HASH_MISMATCH" in issue_types(v)
    assert [i["seq"] for i in v["issues"] if i["type"] == "HASH_MISMATCH"] == [1]  # pinpointed; event 2 is untouched
    assert "BROKEN_LINK" not in issue_types(v)
    assert client.get("/api/audit/DEC-0001", headers=admin).json()["events"][0]["hash_ok"] is False


def test_deleted_event_is_detected_as_missing_and_broken_link(client, admin):
    d = review_decision(client, admin)
    role = role_user(client, admin, "rev_one", "reviewer")
    client.post(f"/api/reviews/{d['decision_id']}/approve", headers=role, json={})
    reject_decision(client, admin)
    sql("DELETE FROM audit_events WHERE seq = 2")
    v = verify(client, admin)
    assert {"MISSING_EVENT", "BROKEN_LINK"} <= issue_types(v)
    miss = next(i for i in v["issues"] if i["type"] == "MISSING_EVENT")
    assert "2..2" in miss["detail"] and miss["seq"] == 3


def test_reordered_timestamps_are_detected(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    sql("UPDATE audit_events SET timestamp = :t WHERE seq = 2", t="2000-01-01T00:00:00.000000Z")
    assert "ORDER_VIOLATION" in issue_types(verify(client, admin))


def test_swapped_sequence_numbers_are_detected(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    sql("UPDATE audit_events SET seq = 99 WHERE seq = 1")
    sql("UPDATE audit_events SET seq = 1 WHERE seq = 2")
    sql("UPDATE audit_events SET seq = 2 WHERE seq = 99")
    assert issue_types(verify(client, admin)) >= {"HASH_MISMATCH", "BROKEN_LINK"}


def test_tampered_decision_record_is_detected_even_if_chain_is_untouched(client, admin):
    d = review_decision(client, admin)
    from app.core.database import SessionLocal
    from app.models import Decision
    with SessionLocal() as db:
        row = db.query(Decision).filter_by(decision_id=d["decision_id"]).one()
        p = dict(row.payload)
        p["risk_level"] = "LOW"
        row.payload = p
        db.commit()
    v = verify(client, admin)
    assert issue_types(v) == {"DECISION_PAYLOAD_MISMATCH"}


def test_deleted_decision_is_detected(client, admin):
    d = review_decision(client, admin)
    sql("DELETE FROM decisions WHERE decision_id = :d", d=d["decision_id"])
    assert "DECISION_MISSING" in issue_types(verify(client, admin))


def test_consistent_rewrite_and_truncation_need_an_external_anchor(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    anchor = verify(client, admin)
    from app.core.database import SessionLocal
    from app.models import AuditEvent
    with SessionLocal() as db:  # attacker edits event 1 and re-hashes the whole chain
        prev = audit.GENESIS
        for e in db.query(AuditEvent).order_by(AuditEvent.seq):
            if e.seq == 1:
                e.data = {**e.data, "risk_level": "LOW"}
            e.prev_hash = prev
            e.hash = audit.recompute(e)
            prev = e.hash
        db.commit()
    assert "HASH_MISMATCH" not in issue_types(verify(client, admin))  # chain alone cannot see a perfect rewrite
    anchored = verify(client, admin, expected_head_hash=anchor["head_hash"])
    assert anchored["valid"] is False and "HEAD_MISMATCH" in issue_types(anchored)
    sql("DELETE FROM audit_events WHERE seq = (SELECT MAX(seq) FROM audit_events)")
    assert "TRUNCATION_OR_EXTENSION" in issue_types(verify(client, admin, expected_head_seq=anchor["head_seq"]))


def test_audit_access_control(client, admin, analyst):
    d = review_decision(client, admin)
    rev = role_user(client, admin, "rev_two", "reviewer")
    for path in ("/api/audit", f"/api/audit/{d['decision_id']}"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=analyst).status_code == 403
        assert client.get(path, headers=rev).status_code == 200
    assert client.post("/api/audit/verify", headers=analyst, json={}).status_code == 403
    assert client.post("/api/audit/verify", json={}).status_code == 401
    assert client.post("/api/audit/verify", headers=rev, json={}).status_code == 200
    assert client.post("/api/audit/verify", headers=admin, json={"expected_head_hash": "abc"}).status_code == 422


def test_audit_listing_filters_and_unknown_decision(client, admin):
    d1, d2 = review_decision(client, admin), reject_decision(client, admin)
    assert events(client, admin, decision_id=d1["decision_id"])["total"] == 1
    assert events(client, admin, event_type="decision_created")["total"] == 2
    assert client.get("/api/audit?page_size=1&page=2", headers=admin).json()["items"][0]["seq"] == 1
    assert client.get("/api/audit/DEC-9999", headers=admin).status_code == 404
    assert d1["decision_id"] != d2["decision_id"]


def test_decision_and_audit_event_are_atomic(client, admin, monkeypatch):
    from tests.helpers import full_set
    inv = full_set(client, admin)

    def boom(*a, **k):
        raise RuntimeError("audit store unavailable")
    monkeypatch.setattr(audit, "append_event", boom)
    with pytest.raises(RuntimeError):
        client.post("/api/decisions/analyze", headers=admin, json={"invoice_document_id": inv["id"], "use_ai": False})
    monkeypatch.undo()
    assert client.get("/api/decisions", headers=admin).json()["total"] == 0  # no decision without its audit event
    assert events(client, admin)["total"] == 0


def test_policy_and_role_changes_are_audited(client, admin):
    pid = next(p["id"] for p in client.get("/api/policies", headers=admin).json() if p["key"] == "amount_tolerance")
    client.put(f"/api/policies/{pid}", headers=admin, json={"params": {"tolerance_pct": 5}})
    client.post("/api/policies", headers=admin, json={"key": "extra_dup", "name": "Extra duplicate rule", "rule_type": "DUPLICATE_INVOICE", "params": {}, "severity": "LOW"})
    role_user(client, admin, "newbie", "reviewer")
    types = [e["event_type"] for e in events(client, admin)["items"]]
    assert {"POLICY_UPDATED", "POLICY_CREATED", "USER_ROLE_CHANGED"} <= set(types)
    upd = next(e for e in events(client, admin, event_type="POLICY_UPDATED")["items"])
    assert upd["decision_id"] == "SYSTEM" and upd["data"]["changes"]["params"]["to"] == {"tolerance_pct": 5.0}
    assert verify(client, admin)["valid"]


def test_garbage_in_a_tampered_row_is_reported_not_crashed(client, admin):
    review_decision(client, admin)
    reject_decision(client, admin)
    for garbage in ("2", "null", '"text"', "[1,2]"):
        sql("UPDATE audit_events SET data = :d WHERE seq = 1", d=garbage)
        v = verify(client, admin)  # must be a clean 200 report, never a 500
        assert v["valid"] is False and "HASH_MISMATCH" in issue_types(v)
        assert client.get("/api/audit", headers=admin, params={"page_size": 5}).status_code == 200
        assert client.get("/api/dashboard/summary", headers=admin).json()["audit_integrity"]["valid"] is False
