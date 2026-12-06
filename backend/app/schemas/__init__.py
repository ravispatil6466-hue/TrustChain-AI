import re
from datetime import datetime, timezone
from typing import Annotated, Generic, TypeVar

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

T = TypeVar("T")


def _utc(v: datetime) -> datetime:
    return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v


UTCDatetime = Annotated[datetime, AfterValidator(_utc)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("username")
    @classmethod
    def _username(cls, v: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", v):
            raise ValueError("username may contain letters, digits, '_', '.', '-' only")
        return v

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("password must be at most 72 bytes")
        return v


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)

    @field_validator("new_password")
    @classmethod
    def _bytes(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("password must be at most 72 bytes")
        return v


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(ORM):
    id: int
    username: str
    role: str
    created_at: UTCDatetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class FactOut(ORM):
    id: int
    fact_id: str
    document_id: int
    filename: str
    doc_type: str
    fact_type: str
    value: str
    raw_text: str
    currency: str | None
    source_ref: str
    method: str
    confidence: float
    created_at: UTCDatetime


class DocumentOut(ORM):
    id: int
    filename: str
    extension: str
    size_bytes: int
    sha256: str
    status: str
    status_message: str | None
    page_count: int
    doc_type: str
    doc_metadata: dict
    uploaded_by: int
    created_at: UTCDatetime
    fact_count: int


class DocumentDetail(DocumentOut):
    text_preview: str
    facts: list[FactOut]
