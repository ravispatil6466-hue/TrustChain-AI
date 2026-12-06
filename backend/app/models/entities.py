from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="analyst")  # admin | reviewer | analyst
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(200))  # sanitized display name
    stored_name: Mapped[str] = mapped_column(String(80), unique=True)  # server-generated
    extension: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), index=True)  # PROCESSED | UNSUPPORTED | FAILED
    status_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    doc_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    pages: Mapped[list] = mapped_column(JSON, default=list)  # per-page text, used for RAG chunking (Day 2)
    doc_type: Mapped[str] = mapped_column(String(20), default="OTHER", index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    facts: Mapped[list["EvidenceFact"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="EvidenceFact.id"
    )

    @property
    def fact_count(self) -> int:
        return len(self.facts)

    @property
    def text_preview(self) -> str:
        return "\n".join(self.pages or [])[:2000]


class EvidenceFact(Base):
    __tablename__ = "evidence_facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    fact_id: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    fact_type: Mapped[str] = mapped_column(String(30), index=True)
    value: Mapped[str] = mapped_column(String(500))  # normalized value
    raw_text: Mapped[str] = mapped_column(String(500))  # exactly as found in the source
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source_ref: Mapped[str] = mapped_column(String(120))  # "page 1, line 4" | "record 2" | "json:$.invoice.amount"
    method: Mapped[str] = mapped_column(String(40))
    confidence: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship(back_populates="facts")

    @property
    def doc_type(self) -> str:
        return self.document.doc_type

    @property
    def filename(self) -> str:
        return self.document.filename


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    source_ref: Mapped[str] = mapped_column(String(80))  # "page 1, lines 3-9"
    page: Mapped[int] = mapped_column(Integer)
    line_start: Mapped[int] = mapped_column(Integer)
    line_end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    emb_local: Mapped[bytes] = mapped_column(LargeBinary)  # deterministic hashed embedding, always present
    emb_gemini: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    gemini_model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    document: Mapped[Document] = relationship(back_populates="chunks")


class Policy(Base):
    __tablename__ = "policies"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(500), default="")
    rule_type: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    severity: Mapped[str] = mapped_column(String(10))  # LOW | MEDIUM | HIGH | CRITICAL
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True)
    on_fail: Mapped[str] = mapped_column(String(10), default="REVIEW")  # REJECT | REVIEW
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    decision_id: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    invoice_document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    invoice_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    vendor_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    amount: Mapped[str | None] = mapped_column(String(30), nullable=True)
    decision: Mapped[str] = mapped_column(String(10), index=True)
    risk_level: Mapped[str] = mapped_column(String(10), index=True)
    risk_score: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    human_review_required: Mapped[bool] = mapped_column(Boolean)
    ai_status: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditEvent(Base):
    """Append-only, hash-chained audit record. One global chain; `seq` is contiguous from 1."""
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    event_id: Mapped[str] = mapped_column(String(20), unique=True)
    decision_id: Mapped[str] = mapped_column(String(20), index=True)  # "SYSTEM" for non-decision events
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    actor: Mapped[str] = mapped_column(String(60))
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timestamp: Mapped[str] = mapped_column(String(40))  # stored as text so the hashed value is byte-exact
    data: Mapped[dict] = mapped_column(JSON)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class ReviewAction(Base):
    __tablename__ = "review_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    decision_row_id: Mapped[int] = mapped_column(ForeignKey("decisions.id"), unique=True)  # one human decision each
    action: Mapped[str] = mapped_column(String(10))  # APPROVE | REJECT | OVERRIDE
    final_decision: Mapped[str] = mapped_column(String(10))
    system_decision: Mapped[str] = mapped_column(String(10))
    ai_recommendation: Mapped[str | None] = mapped_column(String(10), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Outcome(Base):
    """Real-world result for a decision. Comparison fields are an immutable snapshot taken at record time."""
    __tablename__ = "outcomes"
    id: Mapped[int] = mapped_column(primary_key=True)
    decision_row_id: Mapped[int] = mapped_column(ForeignKey("decisions.id"), unique=True)
    outcome_type: Mapped[str] = mapped_column(String(40))
    actual_problem: Mapped[bool] = mapped_column(Boolean)
    predicted_positive: Mapped[bool] = mapped_column(Boolean)
    correct: Mapped[bool] = mapped_column(Boolean)
    notes: Mapped[str] = mapped_column(String(500), default="")
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CalibrationModel(Base):
    __tablename__ = "calibration_models"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int | None] = mapped_column(Integer, nullable=True, unique=True)  # only applied models get a version
    method: Mapped[str] = mapped_column(String(30))
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    n_samples: Mapped[int] = mapped_column(Integer)
    params: Mapped[dict] = mapped_column(JSON)  # isotonic knots {xs, ys}
    metrics: Mapped[dict] = mapped_column(JSON)  # before / after_cv / after_in_sample
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
