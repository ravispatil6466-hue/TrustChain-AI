import numpy as np

from app.services import rag
from tests.helpers import ACME, install_stub, inv_text, master, po_text, put


def test_chunking_keeps_line_provenance():
    chunks = rag.chunk_pages(["A: 1\nB: 2\n\nC: 3"], max_chars=5)
    assert [c["source_ref"] for c in chunks] == ["page 1, lines 1-2", "page 1, line 4"]
    assert chunks[0]["text"] == "A: 1\nB: 2" and chunks[1]["line_start"] == 4


def test_local_embedding_is_deterministic_normalised_and_lexically_meaningful():
    a, b = rag.local_embed("purchase order PO-7788 Acme"), rag.local_embed("purchase order PO-7788 Acme")
    assert np.array_equal(a, b) and abs(np.linalg.norm(a) - 1) < 1e-5
    close = float(a @ rag.local_embed("order PO-7788 from Acme"))
    far = float(a @ rag.local_embed("quarterly weather forecast rainfall"))
    assert close > far + 0.2


def test_faiss_and_numpy_backends_agree():
    rng = np.random.default_rng(1)
    m = rag._normalize(rng.normal(size=(20, 16)).astype(np.float32))
    q = rag._normalize(rng.normal(size=(1, 16)).astype(np.float32))[0]
    vi = rag.VectorIndex(m)
    assert vi.backend == "faiss"
    assert np.allclose(vi.search(q), m @ q, atol=1e-5)


def test_bm25_ranks_the_relevant_text_first():
    texts = ["weather report sunny", "vendor Bright Tools LLP bank account", "invoice number INV-1"]
    s = rag.bm25_scores("Bright Tools bank", texts)
    assert s.index(max(s)) == 1 and s[0] == 0


def test_search_returns_cited_hits_with_explicit_fallback_mode(client, admin):
    master(client, admin)
    put(client, admin, "po1.txt", po_text())
    put(client, admin, "inv1.txt", inv_text())
    r = client.get("/api/evidence/search", params={"q": "Bright Tools bank account"}, headers=admin).json()
    assert r["mode"] == "LOCAL_FALLBACK" and "not configured" in r["fallback_reason"]
    assert r["vector_backend"] == "faiss"
    top = r["hits"][0]
    assert top["filename"] == "vendor_master.csv" and top["doc_type"] == "VENDOR_MASTER"
    for k in ("citation_id", "chunk_id", "document_id", "source_ref", "text", "scores"):
        assert k in top
    assert top["source_ref"].startswith("page 1, line")


def test_metadata_filtering(client, admin):
    master(client, admin)
    put(client, admin, "po1.txt", po_text())
    put(client, admin, "inv1.txt", inv_text())
    hits = client.get("/api/evidence/search", params={"q": ACME, "doc_type": "PURCHASE_ORDER"}, headers=admin).json()["hits"]
    assert hits and {h["doc_type"] for h in hits} == {"PURCHASE_ORDER"}
    none = client.get("/api/evidence/search", params={"q": ACME, "doc_type": "RECEIPT"}, headers=admin).json()
    assert none["hits"] == []
    one = client.get("/api/evidence/search", params={"q": ACME, "document_id": 3}, headers=admin).json()["hits"]
    assert {h["document_id"] for h in one} == {3}


def test_gemini_hybrid_mode_and_graceful_fallback_when_it_fails(client, admin):
    stub = install_stub()
    master(client, admin)
    put(client, admin, "po1.txt", po_text())
    assert stub.embed_calls >= 2  # documents were embedded through the (stubbed) Gemini API
    ok = client.get("/api/evidence/search", params={"q": "Bright Tools bank"}, headers=admin).json()
    assert ok["mode"] == "HYBRID_GEMINI" and ok["fallback_reason"] is None and ok["hits"]
    stub.fail_embed = True  # service outage at query time
    bad = client.get("/api/evidence/search", params={"q": "Bright Tools bank"}, headers=admin)
    assert bad.status_code == 200
    body = bad.json()
    assert body["mode"] == "LOCAL_FALLBACK" and "Gemini embedding unavailable" in body["fallback_reason"] and body["hits"]


def test_upload_survives_gemini_embedding_outage(client, admin):
    stub = install_stub()
    stub.fail_embed = True
    d = put(client, admin, "po1.txt", po_text())
    assert d["status"] == "PROCESSED"
    from app.core.database import SessionLocal
    from app.models import Chunk
    with SessionLocal() as db:
        ch = db.query(Chunk).filter_by(document_id=d["id"]).all()
        assert ch and all(c.emb_gemini is None and c.emb_local for c in ch)
