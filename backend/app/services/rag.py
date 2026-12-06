"""Retrieval-augmented evidence search.

Chunking -> embeddings (Gemini when available + a deterministic local hashed embedding that is ALWAYS stored)
-> FAISS vector index (numpy fallback) -> hybrid ranking (BM25 + dense) -> cited hits.
The retrieval mode is returned with every result so a caller can never mistake fallback for AI retrieval."""
import logging
import math
import re
import zlib
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy.orm import Session

from app.models import Chunk, Document
from app.services.gemini_client import GeminiService, GeminiUnavailable, get_gemini

log = logging.getLogger("trustchain.rag")
LOCAL_DIM = 512
STOP = {"the", "a", "an", "of", "and", "to", "for", "in", "on", "is", "are", "with", "by"}
TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOP]


# ---------- chunking ----------
def chunk_pages(pages: list[str], max_chars: int = 500) -> list[dict]:
    chunks: list[dict] = []
    for p, text in enumerate(pages, start=1):
        buf: list[str] = []
        start = end = None
        size = 0

        def flush():
            nonlocal buf, start, end, size
            if buf:
                ref = f"page {p}, " + (f"line {start}" if start == end else f"lines {start}-{end}")
                chunks.append({"page": p, "line_start": start, "line_end": end, "source_ref": ref, "text": "\n".join(buf)})
            buf, start, end, size = [], None, None, 0

        for n, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            pieces = [line[i:i + max_chars] for i in range(0, len(line), max_chars)] if len(line) > 2 * max_chars else [line]
            for piece in pieces:
                if start is None:
                    start = n
                end = n
                buf.append(piece)
                size += len(piece)
                if size >= max_chars:
                    flush()
        flush()
    return chunks


# ---------- embeddings ----------
def _normalize(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return (m / n).astype(np.float32)


def local_embed(text: str) -> np.ndarray:
    """Deterministic feature-hashed embedding (unigrams + bigrams). Lexical, not semantic."""
    v = np.zeros(LOCAL_DIM, dtype=np.float32)
    toks = tokenize(text)
    for t, c in Counter(toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]).items():
        v[zlib.crc32(t.encode()) % LOCAL_DIM] += 1 + math.log(c)
    return _normalize(v[None, :])[0]


def _b(vec) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def _arr(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


class VectorIndex:
    """FAISS inner-product index over L2-normalised vectors; numpy fallback if FAISS is unavailable."""

    def __init__(self, vectors: np.ndarray):
        self.n = len(vectors)
        try:
            import faiss

            self._idx = faiss.IndexFlatIP(vectors.shape[1])
            self._idx.add(np.ascontiguousarray(vectors))
            self.backend, self._m = "faiss", None
        except ImportError:
            self._idx, self._m, self.backend = None, vectors, "numpy"

    def search(self, q: np.ndarray) -> np.ndarray:
        """Returns the similarity of every indexed vector to q (full ranking, small candidate sets)."""
        q = np.ascontiguousarray(q.reshape(1, -1), dtype=np.float32)
        if self._idx is not None:
            scores, ids = self._idx.search(q, self.n)
            out = np.zeros(self.n, dtype=np.float32)
            for s, i in zip(scores[0], ids[0]):
                if i >= 0:
                    out[i] = s
            return out
        return (self._m @ q[0]).astype(np.float32)


def bm25_scores(query: str, texts: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    docs = [tokenize(t) for t in texts]
    n = len(docs)
    avgdl = (sum(len(d) for d in docs) / n) or 1
    df: Counter = Counter()
    for d in docs:
        df.update(set(d))
    q = set(tokenize(query))
    out = []
    for d in docs:
        tf = Counter(d)
        s = 0.0
        for t in q:
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avgdl))
        out.append(s)
    return out


# ---------- indexing ----------
def index_document(db: Session, doc: Document, gemini: GeminiService | None = None) -> int:
    gem = gemini or get_gemini()
    db.query(Chunk).filter(Chunk.document_id == doc.id).delete()
    pieces = chunk_pages(doc.pages or [])
    if not pieces:
        db.commit()
        return 0
    gvecs, gmodel = None, None
    if gem.enabled:
        try:
            gvecs = gem.embed([p["text"] for p in pieces], task="RETRIEVAL_DOCUMENT")
            gmodel = gem.settings.gemini_embedding_model
        except GeminiUnavailable as e:
            log.warning("Gemini embedding failed for document %s; local embeddings only: %s", doc.id, e)
    for i, p in enumerate(pieces):
        db.add(Chunk(document_id=doc.id, chunk_index=i, source_ref=p["source_ref"], page=p["page"],
                     line_start=p["line_start"], line_end=p["line_end"], text=p["text"],
                     emb_local=_b(local_embed(p["text"])),
                     emb_gemini=_b(gvecs[i]) if gvecs else None, gemini_model=gmodel if gvecs else None))
    db.commit()
    return len(pieces)


# ---------- retrieval ----------
@dataclass
class RetrievalResult:
    mode: str  # HYBRID_GEMINI | LOCAL_FALLBACK
    fallback_reason: str | None
    vector_backend: str
    hits: list[dict] = field(default_factory=list)


def search(db: Session, query: str, k: int = 5, doc_types: list[str] | None = None,
           document_ids: list[int] | None = None, exclude_document_ids: list[int] | None = None,
           gemini: GeminiService | None = None) -> RetrievalResult:
    gem = gemini or get_gemini()
    q = db.query(Chunk, Document).join(Document, Chunk.document_id == Document.id).filter(Document.status == "PROCESSED")
    if doc_types:
        q = q.filter(Document.doc_type.in_(doc_types))
    if document_ids:
        q = q.filter(Document.id.in_(document_ids))
    if exclude_document_ids:
        q = q.filter(~Document.id.in_(exclude_document_ids))
    rows = q.order_by(Chunk.id).all()
    mode, reason, dense, backend = "LOCAL_FALLBACK", None, None, "none"
    if not rows:
        return RetrievalResult(mode, "no indexed chunks match the filters", backend, [])
    texts = [c.text for c, _ in rows]
    bm = np.array(bm25_scores(query, texts), dtype=np.float32)

    if not gem.enabled:
        reason = "Gemini not configured (GEMINI_API_KEY is empty)"
    else:
        idxs = [i for i, (c, _) in enumerate(rows) if c.emb_gemini]
        if not idxs:
            reason = "no chunks have Gemini embeddings yet"
        else:
            try:
                qv = np.array(gem.embed([query], task="RETRIEVAL_QUERY")[0], dtype=np.float32)
                mat = [_arr(rows[i][0].emb_gemini) for i in idxs]
                if all(len(m) == len(qv) for m in mat):
                    vi = VectorIndex(_normalize(np.stack(mat)))
                    sims = vi.search(_normalize(qv[None, :])[0])
                    dense = np.zeros(len(rows), dtype=np.float32)
                    dense[idxs] = sims
                    mode, backend = "HYBRID_GEMINI", vi.backend
                else:
                    reason = "stored embedding dimension differs from the query embedding"
            except GeminiUnavailable as e:
                reason = f"Gemini embedding unavailable: {e}"
    w_bm, w_dense = (0.4, 0.6) if mode == "HYBRID_GEMINI" else (0.6, 0.4)
    if dense is None:
        vi = VectorIndex(np.stack([_arr(c.emb_local) for c, _ in rows]))
        dense, backend = vi.search(local_embed(query)), vi.backend
    dense = np.clip(dense, 0, None)
    bmn = bm / bm.max() if bm.max() > 0 else bm
    dn = dense / dense.max() if dense.max() > 0 else dense
    hybrid = w_bm * bmn + w_dense * dn
    order = [i for i in np.argsort(-hybrid) if hybrid[i] > 0 and (bm[i] > 0 or dense[i] > 0)][:k]
    hits = []
    for rank, i in enumerate(order, start=1):
        c, d = rows[i]
        hits.append({"citation_id": f"C{rank}", "chunk_id": c.id, "document_id": d.id, "filename": d.filename,
                     "doc_type": d.doc_type, "source_ref": c.source_ref, "text": c.text,
                     "scores": {"bm25": round(float(bmn[i]), 4), "dense": round(float(dn[i]), 4), "hybrid": round(float(hybrid[i]), 4)}})
    return RetrievalResult(mode, reason, backend, hits)
