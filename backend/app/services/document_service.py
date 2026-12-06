import hashlib
import logging
import re
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.engines.document_classifier import DOC_TYPES, classify_document
from app.engines.evidence_extractor import extract_facts
from app.models import Document, EvidenceFact, User
from app.services.text_extraction import UnreadableDocument, UnsupportedDocument, parse_document

log = logging.getLogger("trustchain.documents")
ALLOWED_EXT = {".pdf", ".docx", ".csv", ".json", ".txt"}


def sanitize_filename(name: str | None) -> str:
    name = (name or "unnamed").replace("\\", "/").split("/")[-1]
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    return name[:200] or "unnamed"


def _check_magic(ext: str, content: bytes) -> None:
    if ext == ".pdf":
        ok = content[:5] == b"%PDF-"
    elif ext == ".docx":
        ok = content[:4] == b"PK\x03\x04"
    else:
        ok = b"\x00" not in content[:1024]
    if not ok:
        raise AppError(415, "content_mismatch", f"File content does not match the {ext} extension")


def _read_limited(upload: UploadFile, limit: int) -> bytes:
    buf = bytearray()
    while chunk := upload.file.read(64 * 1024):
        buf += chunk
        if len(buf) > limit:
            raise AppError(413, "file_too_large", f"File exceeds the {limit // (1024 * 1024)} MB limit")
    return bytes(buf)


def ingest(db: Session, user: User, upload: UploadFile, doc_type: str | None = None) -> Document:
    s = get_settings()
    if doc_type and doc_type.upper() not in DOC_TYPES:
        raise AppError(422, "invalid_doc_type", f"doc_type must be one of: {', '.join(DOC_TYPES)}")
    filename = sanitize_filename(upload.filename)
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise AppError(415, "unsupported_type",
                       f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    content = _read_limited(upload, s.max_upload_mb * 1024 * 1024)
    if not content:
        raise AppError(422, "empty_file", "The uploaded file is empty")
    _check_magic(ext, content)

    digest = hashlib.sha256(content).hexdigest()
    existing = db.query(Document).filter(Document.sha256 == digest).first()
    if existing:
        raise AppError(409, "duplicate_document", f"Duplicate of document #{existing.id} ({existing.filename})",
                       existing_document_id=existing.id)

    status, message, parsed = "PROCESSED", None, None
    try:
        parsed = parse_document(content, ext)
    except UnsupportedDocument as e:
        status, message = "UNSUPPORTED", str(e)
    except UnreadableDocument as e:
        status, message = "FAILED", str(e)

    stored_name = f"{uuid.uuid4().hex}{ext}"  # server-generated: user input never touches the path
    path = Path(s.upload_dir) / stored_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    try:
        doc = Document(
            filename=filename, stored_name=stored_name, extension=ext, size_bytes=len(content), sha256=digest,
            status=status, status_message=message, uploaded_by=user.id,
            page_count=parsed.page_count if parsed else 0,
            doc_metadata=parsed.metadata if parsed else {}, pages=parsed.pages if parsed else [],
        )
        db.add(doc)
        db.flush()
        if parsed:
            for n, f in enumerate(extract_facts(parsed.units), start=1):
                doc.facts.append(EvidenceFact(
                    fact_id=f"FACT-{doc.id:04d}-{n:03d}", fact_type=f.fact_type, value=f.value,
                    raw_text=f.raw_text, currency=f.currency, source_ref=f.source_ref,
                    method=f.method, confidence=f.confidence,
                ))
        doc.doc_type = doc_type.upper() if doc_type else classify_document(
            filename, parsed.pages if parsed else [], {f.fact_type for f in doc.facts})
        db.commit()  # document + facts commit atomically
    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        log.exception("Failed to persist document %s", filename)
        raise
    if doc.status == "PROCESSED":
        try:
            from app.services import rag
            rag.index_document(db, doc)
        except Exception:  # indexing problems must not lose the upload; backfill retries on next start
            db.rollback()
            log.exception("RAG indexing failed for document %s", doc.id)
    log.info("Ingested document id=%s type=%s status=%s facts=%s", doc.id, doc.doc_type, doc.status, len(doc.facts))
    return doc


def delete_document(db: Session, doc: Document) -> None:
    path = Path(get_settings().upload_dir) / doc.stored_name
    db.delete(doc)
    db.commit()
    path.unlink(missing_ok=True)
