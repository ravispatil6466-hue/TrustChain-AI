from tests.helpers import (approved_decision, grn_text, inv_text, master, po_text, put, review_decision, reject_decision, role_user)

REQUIRED = {"SUPPORTS", "CONTRADICTS", "DERIVED_FROM", "BELONGS_TO", "VIOLATES", "APPROVES", "RESULTS_IN"}


def graph(client, h, **params):
    r = client.get("/api/evidence/graph", headers=h, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def full_chain(client, admin):
    rev = role_user(client, admin, "graph_rev", "reviewer")
    d = review_decision(client, admin)
    client.post(f"/api/reviews/{d['decision_id']}/approve", headers=rev, json={"reason": "Price revision confirmed"})
    client.post("/api/outcomes", headers=rev, json={"decision_id": d["decision_id"], "outcome_type": "PAID_SUCCESSFULLY"})
    return d


def test_graph_contains_every_node_and_relationship_type(client, admin):
    d = full_chain(client, admin)
    g = graph(client, admin, decision_id=d["decision_id"])
    assert {n["type"] for n in g["nodes"]} >= {"document", "invoice", "purchase_order", "vendor", "fact", "policy", "decision", "reviewer", "outcome"}
    assert {e["type"] for e in g["edges"]} >= REQUIRED
    assert g["stats"]["nodes"] == len(g["nodes"]) and g["stats"]["edges"] == len(g["edges"]) and g["stats"]["connected_components"] >= 1
    assert set(g["relations"]) >= REQUIRED


def test_every_edge_is_grounded_and_points_at_real_nodes(client, admin):
    g = graph(client, admin, decision_id=full_chain(client, admin)["decision_id"])
    ids = {n["id"] for n in g["nodes"]}
    assert len(ids) == len(g["nodes"])
    for e in g["edges"]:
        assert e["source"] in ids and e["target"] in ids and e["source"] != e["target"]
        assert e["basis"] in ("evidence", "system_rule") and e["source_detail"]
    assert {e["basis"] for e in g["edges"] if e["type"] == "VIOLATES"} == {"system_rule"}


def test_relationships_mirror_the_decision_record_exactly(client, admin):
    d = full_chain(client, admin)
    g = graph(client, admin, decision_id=d["decision_id"])
    by = lambda t: [e for e in g["edges"] if e["type"] == t]
    c = d["conflicting_evidence"][0]
    contra = by("CONTRADICTS")
    assert len(contra) == len(d["conflicting_evidence"])
    assert (contra[0]["source"], contra[0]["target"]) == (f"fact:{c['evidence_a']['fact_id']}", f"fact:{c['evidence_b']['fact_id']}")
    assert contra[0]["data"]["conflict_type"] == "AMOUNT_MISMATCH" and contra[0]["data"]["severity"] == c["severity"]
    failed = {r["key"] for r in d["policy_results"] if r["status"] == "FAIL"}
    assert {e["target"] for e in by("VIOLATES")} == {f"policy:{k}" for k in failed} and all(e["source"] == f"decision:{d['decision_id']}" for e in by("VIOLATES"))
    assert {e["source"] for e in by("SUPPORTS")} == {f"fact:{s['fact_id']}" for s in d["supporting_evidence"]}
    assert all(e["target"] == f"decision:{d['decision_id']}" for e in by("SUPPORTS"))
    assert [e["source"] for e in by("APPROVES")] == [n["id"] for n in g["nodes"] if n["type"] == "reviewer"]
    assert len(by("RESULTS_IN")) == 1 and by("RESULTS_IN")[0]["source"] == f"decision:{d['decision_id']}"
    for e in by("DERIVED_FROM"):  # every fact points to the document it came from
        if e["source"].startswith("fact:"):
            assert e["target"] == f"doc:{next(n for n in g['nodes'] if n['id'] == e['source'])['data']['document_id']}"


def test_clean_decision_has_no_conflict_or_violation_edges_and_no_reviewer(client, admin):
    d = approved_decision(client, admin)
    g = graph(client, admin, decision_id=d["decision_id"])
    types = {e["type"] for e in g["edges"]}
    assert "CONTRADICTS" not in types and "VIOLATES" not in types and "APPROVES" not in types and "RESULTS_IN" not in types
    assert {"SUPPORTS", "DERIVED_FROM", "BELONGS_TO"} <= types
    assert not [n for n in g["nodes"] if n["type"] in ("reviewer", "outcome")]


def test_rejection_by_a_reviewer_is_a_rejects_edge(client, admin):
    rev = role_user(client, admin, "graph_rev2", "reviewer")
    d = reject_decision(client, admin)
    client.post(f"/api/reviews/{d['decision_id']}/reject", headers=rev, json={})
    types = {e["type"] for e in graph(client, admin, decision_id=d["decision_id"])["edges"]}
    assert "REJECTS" in types and "APPROVES" not in types and "VIOLATES" in types


def test_graph_without_decisions_never_invents_decision_nodes(client, admin):
    master(client, admin)
    put(client, admin, "po.txt", po_text())
    g = graph(client, admin)
    assert {n["type"] for n in g["nodes"]} >= {"document", "purchase_order", "vendor"}
    assert not [n for n in g["nodes"] if n["type"] in ("decision", "policy", "reviewer", "outcome")]
    assert not {e["type"] for e in g["edges"]} & {"SUPPORTS", "CONTRADICTS", "VIOLATES", "APPROVES", "RESULTS_IN"}


def test_global_graph_options_and_errors(client, admin):
    d1, d2 = review_decision(client, admin), reject_decision(client, admin)
    g = graph(client, admin)
    assert {f"decision:{d1['decision_id']}", f"decision:{d2['decision_id']}"} <= {n["id"] for n in g["nodes"]}
    no_facts = graph(client, admin, include_facts="false")
    assert not [n for n in no_facts["nodes"] if n["type"] == "fact"] and not [e for e in no_facts["edges"] if e["type"] in ("SUPPORTS", "CONTRADICTS")]
    small = graph(client, admin, max_nodes=50)
    assert small["include_facts"] in (True, False) and (small["truncated"] is False or not [n for n in small["nodes"] if n["type"] == "fact"])
    assert client.get("/api/evidence/graph", headers=admin, params={"decision_id": "DEC-9999"}).status_code == 404
    assert client.get("/api/evidence/graph").status_code == 401
    assert client.get("/api/evidence/graph", headers=admin, params={"max_nodes": 5}).status_code == 422


def test_policy_conflict_links_policy_nodes(client, admin):
    client.post("/api/policies", headers=admin, json={"key": "tol_loose", "name": "Loose tolerance", "rule_type": "AMOUNT_TOLERANCE", "params": {"tolerance_pct": 10}, "severity": "LOW"})
    d = review_decision(client, admin)
    g = graph(client, admin, decision_id=d["decision_id"])
    pc = [e for e in g["edges"] if e["type"] == "CONTRADICTS" and e["data"]["conflict_type"] == "POLICY_CONFLICT"]
    assert len(pc) == 1 and pc[0]["source"].startswith("policy:") and pc[0]["target"].startswith("policy:")


def test_graph_route_does_not_shadow_evidence_lookup(client, admin):
    d = approved_decision(client, admin)
    ev = client.get("/api/evidence?page_size=1", headers=admin).json()["items"][0]
    assert client.get(f"/api/evidence/{ev['id']}", headers=admin).json()["fact_id"] == ev["fact_id"]
