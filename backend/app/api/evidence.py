from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import Document, EvidenceFact, User
from app.schemas import FactOut, Page
from app.security.auth import get_current_user
from app.services import graph_service, rag

router = APIRouter(prefix="/api/evidence", tags=["evidence"])


@router.get("", response_model=Page[FactOut])
def list_evidence(
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
    document_id: int | None = None, fact_type: str | None = None, doc_type: str | None = None,
    text: str | None = Query(None, max_length=100), db: Session = Depends(get_db), _: User = Depends(get_current_user),
):
    q = db.query(EvidenceFact)
    if document_id:
        q = q.filter(EvidenceFact.document_id == document_id)
    if fact_type:
        q = q.filter(EvidenceFact.fact_type == fact_type)
    if doc_type:
        q = q.join(Document, EvidenceFact.document_id == Document.id).filter(Document.doc_type == doc_type.upper())
    if text:
        t = text.strip()
        q = q.filter(or_(EvidenceFact.value.contains(t, autoescape=True), EvidenceFact.raw_text.contains(t, autoescape=True), EvidenceFact.fact_id.contains(t.upper(), autoescape=True)))
    total = q.count()
    items = q.order_by(EvidenceFact.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/search")
def search_evidence(q: str = Query(min_length=2, max_length=300), k: int = Query(5, ge=1, le=20), doc_type: str | None = None,
                    document_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    res = rag.search(db, q, k=k, doc_types=[doc_type.upper()] if doc_type else None,
                     document_ids=[document_id] if document_id else None)
    return {"query": q, "mode": res.mode, "fallback_reason": res.fallback_reason, "vector_backend": res.vector_backend, "hits": res.hits}


@router.get("/graph")
def evidence_graph(decision_id: str | None = None, include_facts: bool = True, max_nodes: int = Query(600, ge=50, le=5000),
                   db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return graph_service.build_graph(db, decision_id, include_facts, max_nodes)


@router.get("/{evidence_id}", response_model=FactOut)
def get_evidence(evidence_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    fact = db.get(EvidenceFact, evidence_id)
    if not fact:
        raise AppError(404, "not_found", "Evidence not found")
    return fact
