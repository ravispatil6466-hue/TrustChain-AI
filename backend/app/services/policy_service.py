import json
import logging
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Policy
from app.schemas.policy import PolicyIn, validate_params

log = logging.getLogger("trustchain.policies")


def checked_params(rule_type: str, params: dict) -> dict:
    try:
        return validate_params(rule_type, params)
    except ValidationError as e:
        err = e.errors()[0]
        raise AppError(422, "invalid_policy_params", f"Invalid params for {rule_type}: {'.'.join(map(str, err['loc']))} {err['msg']}")


def seed_defaults(db: Session) -> int:
    if db.query(Policy).count():
        return 0
    path = Path(get_settings().policy_file)
    if not path.exists():
        log.warning("Default policy file not found: %s", path)
        return 0
    n = 0
    for raw in json.loads(path.read_text(encoding="utf-8")):
        p = PolicyIn(**raw)
        db.add(Policy(**{**p.model_dump(), "params": checked_params(p.rule_type, p.params)}))
        n += 1
    db.commit()
    log.info("Seeded %s default policies", n)
    return n
