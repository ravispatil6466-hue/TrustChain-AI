from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas import ORM, UTCDatetime

RuleType = Literal["AMOUNT_TOLERANCE", "VENDOR_REGISTERED", "APPROVAL_REQUIRED", "RECEIPT_REQUIRED",
                   "DUPLICATE_INVOICE", "MANDATORY_DOCUMENTS", "HIGH_RISK_REVIEW"]
Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class _P(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AmountTolerance(_P):
    tolerance_pct: float = Field(ge=0, le=100)


class VendorRegistered(_P):
    allowed_statuses: list[str] = Field(min_length=1)


class Threshold(_P):
    threshold_amount: float = Field(ge=0)


class NoParams(_P):
    pass


class MandatoryDocs(_P):
    required_types: list[Literal["PURCHASE_ORDER", "VENDOR_MASTER", "APPROVAL", "RECEIPT"]] = Field(min_length=1)


class HighRisk(_P):
    risk_levels: list[Literal["MEDIUM", "HIGH"]] = Field(min_length=1)


PARAM_MODELS = {"AMOUNT_TOLERANCE": AmountTolerance, "VENDOR_REGISTERED": VendorRegistered, "APPROVAL_REQUIRED": Threshold,
                "RECEIPT_REQUIRED": Threshold, "DUPLICATE_INVOICE": NoParams, "MANDATORY_DOCUMENTS": MandatoryDocs,
                "HIGH_RISK_REVIEW": HighRisk}


def validate_params(rule_type: str, params: dict) -> dict:
    return PARAM_MODELS[rule_type](**params).model_dump()


class PolicyIn(BaseModel):
    key: str = Field(min_length=3, max_length=60, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=500)
    rule_type: RuleType
    params: dict = {}
    severity: Severity
    mandatory: bool = True
    on_fail: Literal["REJECT", "REVIEW"] = "REVIEW"
    enabled: bool = True

    @field_validator("params")
    @classmethod
    def _not_huge(cls, v: dict) -> dict:
        if len(str(v)) > 2000:
            raise ValueError("params too large")
        return v


class PolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    params: dict | None = None
    severity: Severity | None = None
    mandatory: bool | None = None
    on_fail: Literal["REJECT", "REVIEW"] | None = None
    enabled: bool | None = None


class PolicyOut(ORM):
    id: int
    key: str
    name: str
    description: str
    rule_type: str
    params: dict
    severity: str
    mandatory: bool
    on_fail: str
    enabled: bool
    created_at: UTCDatetime
    updated_at: UTCDatetime
