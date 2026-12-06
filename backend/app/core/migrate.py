"""Lightweight, idempotent upgrades for databases created by earlier builds (no Alembic needed at this scale)."""
import logging

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

log = logging.getLogger("trustchain.migrate")


def add_missing_columns(engine) -> list[str]:
    changes = []
    cols = {c["name"] for c in inspect(engine).get_columns("documents")}
    if "doc_type" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE documents ADD COLUMN doc_type VARCHAR(20) DEFAULT 'OTHER'"))
            conn.execute(text("UPDATE documents SET doc_type = NULL"))  # NULL marks 'needs classification'
        changes.append("documents.doc_type")
    return changes


def backfill(db: Session) -> None:
    """Classify documents lacking a type and build RAG chunks for documents lacking them."""
    from app.engines.document_classifier import classify_document
    from app.models import Chunk, Document
    from app.services import rag

    for doc in db.query(Document).filter(Document.doc_type.is_(None)).all():
        doc.doc_type = classify_document(doc.filename, doc.pages or [], {f.fact_type for f in doc.facts})
        log.info("Classified document %s as %s", doc.id, doc.doc_type)
    db.commit()
    have = {r[0] for r in db.query(Chunk.document_id).distinct().all()}
    for doc in db.query(Document).filter(Document.status == "PROCESSED").all():
        if doc.id not in have and doc.pages:
            try:
                rag.index_document(db, doc)
            except Exception:
                db.rollback()
                log.exception("Backfill indexing failed for document %s", doc.id)
