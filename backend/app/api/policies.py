from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import Policy, User
from app.schemas.policy import PolicyIn, PolicyOut, PolicyUpdate
from app.security.auth import get_current_user, require_roles
from app.services import audit_service as audit
from app.services.policy_service import checked_params

router = APIRouter(prefix="/api/policies", tags=["policies"])


@router.get("", response_model=list[PolicyOut])
def list_policies(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return db.query(Policy).order_by(Policy.id).all()


@router.post("", response_model=PolicyOut, status_code=201)
def create_policy(body: PolicyIn, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    if db.query(Policy).filter(Policy.key == body.key).first():
        raise AppError(409, "policy_key_taken", "A policy with this key already exists")
    p = Policy(**{**body.model_dump(), "params": checked_params(body.rule_type, body.params)})
    with audit.transaction(db):
        db.add(p)
        db.flush()
        audit.append_event(db, "SYSTEM", "POLICY_CREATED", user, {"policy_id": p.id, "key": p.key, "rule_type": p.rule_type,
                                                                     "params": p.params, "severity": p.severity, "mandatory": p.mandatory,
                                                                     "on_fail": p.on_fail, "enabled": p.enabled})
    return p


@router.put("/{policy_id}", response_model=PolicyOut)
def update_policy(policy_id: int, body: PolicyUpdate, db: Session = Depends(get_db), user: User = Depends(require_roles("admin"))):
    p = db.get(Policy, policy_id)
    if not p:
        raise AppError(404, "not_found", "Policy not found")
    data = body.model_dump(exclude_unset=True)
    if "params" in data:
        data["params"] = checked_params(p.rule_type, data["params"] or {})
    changes = {}
    with audit.transaction(db):
        for k, v in data.items():
            if v is None and k != "params":
                continue
            if getattr(p, k) != v:
                changes[k] = {"from": getattr(p, k), "to": v}
            setattr(p, k, v)
        audit.append_event(db, "SYSTEM", "POLICY_UPDATED", user, {"policy_id": p.id, "key": p.key, "changes": changes})
    return p
