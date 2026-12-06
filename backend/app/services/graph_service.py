"""Evidence graph built with NetworkX. Every edge carries `basis` ("evidence" = a recorded fact/decision field supports it,
"system_rule" = an explicit system rule produced it) and `source` (what exactly). Nothing is inferred or invented."""
import networkx as nx
from sqlalchemy.orm import Session

from app.engines.case_builder import _record_key, by_type, fact_dict, first, norm_id, norm_name
from app.models import Decision, Document, Outcome, Policy, ReviewAction, User
from app.services.decision_service import resolve_decision

RELATIONS = {
    "SUPPORTS": "A fact the decision relied on without any conflict",
    "CONTRADICTS": "Two facts that disagree (from a recorded conflict)",
    "DERIVED_FROM": "A fact was extracted from a document, or a decision used a document as evidence",
    "BELONGS_TO": "A document or business entity belongs to another entity (invoice to PO or vendor)",
    "VIOLATES": "A decision failed a policy",
    "APPROVES": "A reviewer approved the decision (or overrode it to APPROVE)",
    "REJECTS": "A reviewer rejected the decision (or overrode it to REJECT). Added beside the seven required relations",
    "RESULTS_IN": "A decision led to a recorded real-world outcome",
}


def _vendor_key(facts: dict) -> tuple[str, str] | None:
    vid, name = first(facts, "vendor_id"), first(facts, "vendor_name")
    if vid:
        return f"vendor:{norm_id(vid['value'])}", (name or vid)["value"]
    if name:
        return f"vendor:{norm_name(name['value'])}", name["value"]
    return None


def _build(db: Session, decisions: list[Decision], doc_ids: set[int], include_facts: bool) -> nx.MultiDiGraph:
    G = nx.MultiDiGraph()

    def node(nid, ntype, label, **data):
        if nid not in G:
            G.add_node(nid, type=ntype, label=label, **data)

    def edge(u, v, rel, basis, source, **data):
        if u in G and v in G and not G.has_edge(u, v, key=rel):
            G.add_edge(u, v, key=rel, type=rel, basis=basis, source=source, **data)

    docs = db.query(Document).filter(Document.id.in_(doc_ids), Document.status == "PROCESSED").all() if doc_ids else []
    for d in docs:
        facts = by_type([fact_dict(f, d) for f in d.facts])
        did = f"doc:{d.id}"
        node(did, "document", d.filename, doc_type=d.doc_type, document_id=d.id)
        vk = _vendor_key(facts)
        if d.doc_type == "INVOICE" and first(facts, "invoice_id"):
            f = first(facts, "invoice_id")
            iid = f"invoice:{norm_id(f['value'])}"
            node(iid, "invoice", f["value"])
            edge(did, iid, "BELONGS_TO", "evidence", f"invoice_id fact {f['fact_id']}")
            if vk:
                node(vk[0], "vendor", vk[1])
                edge(iid, vk[0], "BELONGS_TO", "evidence", "vendor facts on the invoice")
            for p in facts.get("po_number", [])[:3]:
                pid = f"po:{norm_id(p['value'])}"
                node(pid, "purchase_order", p["value"])
                edge(iid, pid, "BELONGS_TO", "evidence", f"po_number fact {p['fact_id']} on the invoice")
        elif d.doc_type in ("PURCHASE_ORDER", "RECEIPT", "APPROVAL") and first(facts, "po_number"):
            p = first(facts, "po_number")
            pid = f"po:{norm_id(p['value'])}"
            node(pid, "purchase_order", p["value"])
            edge(did, pid, "BELONGS_TO", "evidence", f"po_number fact {p['fact_id']}")
            if d.doc_type == "PURCHASE_ORDER" and vk:
                node(vk[0], "vendor", vk[1])
                edge(pid, vk[0], "BELONGS_TO", "evidence", "vendor facts on the purchase order")
        elif d.doc_type == "VENDOR_MASTER":
            groups: dict[str, list[dict]] = {}
            for fs in facts.values():
                for f in fs:
                    groups.setdefault(_record_key(f["source_ref"]), []).append(f)
            for g in groups.values():
                k = _vendor_key(by_type(g))
                if k:
                    node(k[0], "vendor", k[1])
                    edge(did, k[0], "BELONGS_TO", "evidence", "vendor master record")
        if include_facts:
            for f in d.facts:
                fid = f"fact:{f.fact_id}"
                node(fid, "fact", f"{f.fact_type}: {f.value}", fact_type=f.fact_type, value=f.value, source_ref=f.source_ref,
                     confidence=f.confidence, document_id=d.id)
                edge(fid, did, "DERIVED_FROM", "evidence", f"extraction record {f.fact_id} ({f.method})")

    policies = {p.id: p for p in db.query(Policy).all()}
    by_key = {p.key: p for p in policies.values()}

    def policy_node(p: Policy):
        node(f"policy:{p.key}", "policy", p.name, key=p.key, rule_type=p.rule_type, severity=p.severity, mandatory=p.mandatory)
        return f"policy:{p.key}"

    for dec in decisions:
        pl = dec.payload
        did = f"decision:{dec.decision_id}"
        node(did, "decision", dec.decision_id, decision=dec.decision, risk_level=dec.risk_level, confidence=dec.confidence,
             invoice_number=dec.invoice_number, vendor_name=dec.vendor_name)
        for doc_id in doc_ids:
            if f"doc:{doc_id}" in G and (doc_id == dec.invoice_document_id or any(
                    e["document_id"] == doc_id for e in pl.get("supporting_evidence", []))):
                edge(did, f"doc:{doc_id}", "DERIVED_FROM", "evidence", "document supplied evidence for this decision")
        for e in pl.get("supporting_evidence", []):
            edge(f"fact:{e['fact_id']}", did, "SUPPORTS", "evidence", f"{e['fact_id']} used without conflict ({e.get('citation', '')})")
        for c in pl.get("conflicting_evidence", []):
            ends = []
            for ev in (c["evidence_a"], c["evidence_b"]):
                if ev["fact_id"].startswith("POLICY-"):
                    p = policies.get(int(ev["fact_id"].split("-")[1]))
                    ends.append(policy_node(p) if p else None)
                else:
                    ends.append(f"fact:{ev['fact_id']}")
            if ends[0] and ends[1]:
                edge(ends[0], ends[1], "CONTRADICTS", "evidence", f"{c['conflict_type']} in {dec.decision_id}",
                     conflict_type=c["conflict_type"], severity=c["severity"], explanation=c["explanation"])
        for r in pl.get("policy_results", []):
            if r["status"] == "FAIL" and r["key"] in by_key:
                edge(did, policy_node(by_key[r["key"]]), "VIOLATES", "system_rule", f"policy evaluation: {r['message']}",
                     mandatory=r["mandatory"], on_fail=r["on_fail"], message=r["message"])
        for ra in db.query(ReviewAction).filter_by(decision_row_id=dec.id):
            u = db.get(User, ra.reviewer_id)
            rid = f"reviewer:{ra.reviewer_id}"
            node(rid, "reviewer", u.username if u else str(ra.reviewer_id), role=u.role if u else None)
            edge(rid, did, "APPROVES" if ra.final_decision == "APPROVE" else "REJECTS", "evidence",
                 f"review action #{ra.id} ({ra.action})", action=ra.action, reason=ra.reason)
        for o in db.query(Outcome).filter_by(decision_row_id=dec.id):
            oid = f"outcome:{o.id}"
            node(oid, "outcome", o.outcome_type, correct=o.correct, actual_problem=o.actual_problem)
            edge(did, oid, "RESULTS_IN", "evidence", f"recorded outcome #{o.id}", correct=o.correct)
    return G


def build_graph(db: Session, decision_ref: str | None = None, include_facts: bool = True, max_nodes: int = 600) -> dict:
    if decision_ref:
        row = resolve_decision(db, decision_ref)
        decisions = [row]
        pl = row.payload
        ids = {row.invoice_document_id}
        for e in pl.get("supporting_evidence", []):
            ids.add(e["document_id"])
        for c in pl.get("conflicting_evidence", []):
            ids |= {c["evidence_a"]["document_id"], c["evidence_b"]["document_id"]}
        for r in pl.get("policy_results", []):
            ids |= {e["document_id"] for e in r.get("evidence", [])}
        ids.discard(0)
    else:
        decisions = db.query(Decision).order_by(Decision.id).all()
        ids = {i for (i,) in db.query(Document.id).filter(Document.status == "PROCESSED")}
    G = _build(db, decisions, ids, include_facts)
    truncated = False
    if G.number_of_nodes() > max_nodes and include_facts:
        G, truncated, include_facts = _build(db, decisions, ids, False), True, False
    nodes = [{"id": n, "type": d["type"], "label": d["label"], "data": {k: v for k, v in d.items() if k not in ("type", "label")}}
             for n, d in sorted(G.nodes(data=True))]
    edges = [{"source": u, "target": v, "type": k, "basis": d["basis"], "source_detail": d["source"],
              "data": {a: b for a, b in d.items() if a not in ("type", "basis", "source")}} for u, v, k, d in sorted(G.edges(keys=True, data=True), key=lambda e: (e[0], e[1], e[2]))]
    types, rels = {}, {}
    for n in nodes:
        types[n["type"]] = types.get(n["type"], 0) + 1
    for e in edges:
        rels[e["type"]] = rels.get(e["type"], 0) + 1
    return {"nodes": nodes, "edges": edges, "relations": RELATIONS, "truncated": truncated, "include_facts": include_facts,
            "stats": {"nodes": len(nodes), "edges": len(edges), "node_types": types, "edge_types": rels,
                      "connected_components": nx.number_weakly_connected_components(G) if nodes else 0,
                      "isolated_nodes": sum(1 for n in G if G.degree(n) == 0)},
            "note": "Every edge is derived from a recorded fact, decision field, review action or outcome (basis=evidence) or from an explicit policy evaluation (basis=system_rule)."}
