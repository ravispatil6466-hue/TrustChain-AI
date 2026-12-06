from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import User
from app.schemas import UserOut
from app.security.auth import require_roles
from app.services import audit_service as audit

router = APIRouter(prefix="/api/users", tags=["users"])


class RoleIn(BaseModel):
    role: Literal["admin", "analyst", "reviewer"]


@router.get("", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return db.query(User).order_by(User.id).all()


@router.put("/{user_id}/role", response_model=UserOut)
def set_role(user_id: int, body: RoleIn, db: Session = Depends(get_db), admin: User = Depends(require_roles("admin"))):
    target = db.get(User, user_id)
    if not target:
        raise AppError(404, "not_found", "User not found")
    if target.role == "admin" and body.role != "admin" and db.query(User).filter(User.role == "admin").count() == 1:
        raise AppError(409, "last_admin", "Cannot remove the last administrator")
    old = target.role
    with audit.transaction(db):
        target.role = body.role
        audit.append_event(db, "SYSTEM", "USER_ROLE_CHANGED", admin, {"user_id": target.id, "username": target.username, "from": old, "to": body.role})
    return target
