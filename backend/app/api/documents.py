from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import Document, User
from app.schemas import DocumentDetail, DocumentOut, Page
from app.security.auth import get_current_user
from app.services import document_service

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentDetail, status_code=201)
def upload(file: UploadFile = File(...), doc_type: str | None = Form(None), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return document_service.ingest(db, user, file, doc_type or None)


@router.get("", response_model=Page[DocumentOut])
def list_documents(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), status: str | None = None,
    doc_type: str | None = None, q: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db), _: User = Depends(get_current_user),
):
    query = db.query(Document)
    if status:
        query = query.filter(Document.status == status.upper())
    if doc_type:
        query = query.filter(Document.doc_type == doc_type.upper())
    if q:
        query = query.filter(Document.filename.contains(q.strip(), autoescape=True))
    total = query.count()
    items = query.order_by(Document.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


def _get(db: Session, doc_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if not doc:
        raise AppError(404, "not_found", "Document not found")
    return doc


@router.get("/{doc_id}", response_model=DocumentDetail)
def get_document(doc_id: int, db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return _get(db, doc_id)


@router.delete("/{doc_id}", status_code=204)
def delete(doc_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    doc = _get(db, doc_id)
    if user.role != "admin" and doc.uploaded_by != user.id:
        raise AppError(403, "forbidden", "Only the uploader or an admin can delete this document")
    document_service.delete_document(db, doc)


@router.put("/{doc_id}/type", response_model=DocumentOut)
def set_type(doc_id: int, body: dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from app.engines.document_classifier import DOC_TYPES
    doc = _get(db, doc_id)
    if user.role != "admin" and doc.uploaded_by != user.id:
        raise AppError(403, "forbidden", "Only the uploader or an admin can reclassify this document")
    t = str(body.get("doc_type", "")).upper()
    if t not in DOC_TYPES:
        raise AppError(422, "invalid_doc_type", f"doc_type must be one of: {', '.join(DOC_TYPES)}")
    doc.doc_type = t
    db.commit()
    return doc
