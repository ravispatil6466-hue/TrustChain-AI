"""Tamper-evident audit trail: a single SHA-256 hash chain.

hash = SHA-256(canonical_json({seq, event_id, decision_id, event_type, actor, actor_id, timestamp, data, prev_hash}))

Trust model: the chain makes modification, deletion, reordering and insertion of past events *detectable* by anyone who
re-verifies it. It does NOT make them impossible: an attacker with database write access can rewrite the whole chain
consistently, and deleting the newest events leaves a still-valid prefix. Both are only detectable against an
independently stored head hash/seq (see `verify_chain(expected_head_hash=..., expected_head_seq=...)`)."""
import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AuditEvent, Decision, User

GENESIS = "0" * 64
_lock = threading.RLock()  # serialises chain appends within this process; UNIQUE(seq) guards other processes


def canonical(obj) -> str:
    """Deterministic serialisation: sorted keys, no whitespace, UTF-8 preserved, NaN rejected."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=str)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now_ts() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def event_hash(seq, event_id, decision_id, event_type, actor, actor_id, timestamp, data, prev_hash) -> str:
    return sha256_hex(canonical({"seq": seq, "event_id": event_id, "decision_id": decision_id, "event_type": event_type,
                                 "actor": actor, "actor_id": actor_id, "timestamp": timestamp, "data": data, "prev_hash": prev_hash}))


def payload_hash(payload: dict) -> str:
    return sha256_hex(canonical(payload))


@contextmanager
def transaction(db: Session):
    """Atomic unit: the business change and its audit event(s) commit together or not at all."""
    with _lock:
        try:
            yield
            db.commit()
        except Exception:
            db.rollback()
            raise


def append_event(db: Session, decision_id: str, event_type: str, actor: User | None, data: dict) -> AuditEvent:
    """Adds the next event to the chain inside the caller's transaction (call within `transaction`)."""
    last = db.query(AuditEvent).order_by(AuditEvent.seq.desc()).first()
    seq = last.seq + 1 if last else 1
    ts = now_ts()
    if last and ts < last.timestamp:  # never let a clock step backwards break ordering
        ts = last.timestamp
    clean = json.loads(canonical(data))
    name, aid = (actor.username, actor.id) if actor else ("system", None)
    eid = f"EVT-{seq:06d}"
    prev = last.hash if last else GENESIS
    ev = AuditEvent(seq=seq, event_id=eid, decision_id=decision_id, event_type=event_type, actor=name, actor_id=aid,
                    timestamp=ts, data=clean, prev_hash=prev,
                    hash=event_hash(seq, eid, decision_id, event_type, name, aid, ts, clean, prev))
    db.add(ev)
    db.flush()
    return ev


def recompute(e: AuditEvent) -> str:
    return event_hash(e.seq, e.event_id, e.decision_id, e.event_type, e.actor, e.actor_id, e.timestamp, e.data, e.prev_hash)


def verify_chain(db: Session, expected_head_hash: str | None = None, expected_head_seq: int | None = None) -> dict:
    events = db.query(AuditEvent).order_by(AuditEvent.seq).all()
    issues: list[dict] = []

    def issue(kind, e, detail):
        issues.append({"type": kind, "seq": e.seq if e else None, "event_id": e.event_id if e else None, "detail": detail})

    prev_hash, expected_seq, prev_ts = GENESIS, 1, None
    for e in events:
        if e.seq > expected_seq:
            issue("MISSING_EVENT", e, f"Event(s) with seq {expected_seq}..{e.seq - 1} are missing from the chain")
            expected_seq = e.seq
        elif e.seq < expected_seq:
            issue("ORDER_VIOLATION", e, f"seq {e.seq} appears after seq {expected_seq - 1}")
        if e.prev_hash != prev_hash:
            issue("BROKEN_LINK", e, "prev_hash does not match the hash of the preceding event")
        if recompute(e) != e.hash:
            issue("HASH_MISMATCH", e, "Stored hash does not match the event contents (event was modified)")
        if prev_ts is not None and e.timestamp < prev_ts:
            issue("ORDER_VIOLATION", e, f"timestamp {e.timestamp} is earlier than the preceding event ({prev_ts})")
        prev_hash, prev_ts, expected_seq = e.hash, e.timestamp, expected_seq + 1
    for e in events:  # bind decisions to the audit trail
        if e.event_type == "DECISION_CREATED":
            row = db.query(Decision).filter(Decision.decision_id == e.decision_id).first()
            if row is None:
                issue("DECISION_MISSING", e, "The decision referenced by this event no longer exists")
            elif not isinstance(e.data, dict) or payload_hash(row.payload) != e.data.get("payload_sha256"):
                issue("DECISION_PAYLOAD_MISMATCH", e, "The stored decision differs from the one recorded when it was created")
    head = events[-1] if events else None
    if expected_head_seq is not None and (head.seq if head else 0) != expected_head_seq:
        issue("TRUNCATION_OR_EXTENSION", head, f"Chain head seq is {head.seq if head else 0}, expected {expected_head_seq}")
    if expected_head_hash is not None and (head.hash if head else GENESIS) != expected_head_hash:
        issue("HEAD_MISMATCH", head, "Chain head hash differs from the externally recorded value")
    return {"valid": not issues, "events_checked": len(events), "head_seq": head.seq if head else 0,
            "head_hash": head.hash if head else GENESIS, "issues": issues, "verified_at": now_ts(),
            "checks": ["hash recomputation", "prev-hash links", "contiguous sequence (missing events)", "sequence and timestamp ordering",
                       "decision payload binding"] + (["external head anchor"] if expected_head_hash or expected_head_seq is not None else []),
            "trust_note": "Hash chaining provides tamper evidence, not absolute immutability: someone with database write access can "
                          "rewrite the chain consistently. Record head_hash/head_seq outside this database to detect that."}


def event_view(e: AuditEvent) -> dict:
    return {"id": e.id, "seq": e.seq, "event_id": e.event_id, "decision_id": e.decision_id, "event_type": e.event_type,
            "actor": e.actor, "actor_id": e.actor_id, "timestamp": e.timestamp, "data": e.data,
            "prev_hash": e.prev_hash, "hash": e.hash, "hash_ok": recompute(e) == e.hash}
