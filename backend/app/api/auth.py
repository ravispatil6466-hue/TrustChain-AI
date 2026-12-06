from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.models import User
from app.schemas import PasswordChange, TokenOut, UserCreate, UserLogin, UserOut
from app.services import audit_service as audit
from app.security.auth import create_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: UserCreate, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == body.username).first():
        raise AppError(409, "username_taken", "Username already exists")
    # First account bootstraps the system as admin; everyone else starts as analyst.
    role = "admin" if db.query(User).count() == 0 else "analyst"
    user = User(username=body.username, password_hash=hash_password(body.password), role=role)
    db.add(user)
    db.commit()
    return user


@router.post("/login", response_model=TokenOut)
def login(body: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise AppError(401, "invalid_credentials", "Invalid username or password")
    return TokenOut(access_token=create_token(user), user=user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChange, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # 400, not 401: a wrong current password must not look like an expired session to the client
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "invalid_current_password", "Current password is incorrect")
    if body.new_password == body.current_password:
        raise AppError(422, "password_unchanged", "The new password must differ from the current one")
    with audit.transaction(db):
        user.password_hash = hash_password(body.new_password)
        audit.append_event(db, "SYSTEM", "USER_PASSWORD_CHANGED", user, {"user_id": user.id, "username": user.username})
