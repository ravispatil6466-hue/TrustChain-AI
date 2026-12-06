import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.models import Policy, User
from app.security.auth import get_current_user, require_roles
from app.services.document_service import ALLOWED_EXT
from app.services.gemini_client import GeminiUnavailable, get_gemini

router = APIRouter(prefix="/api/settings", tags=["settings"])
APP_VERSION = "0.4.0"


class Ping(BaseModel):
    ok: bool


def _vector_backend() -> str:
    try:
        import faiss  # noqa: F401
        return "faiss"
    except ImportError:
        return "numpy"


@router.get("/system")
def system_info(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Non-secret runtime configuration. API keys and the signing secret are never returned."""
    s, gem = get_settings(), get_gemini()
    return {
        "app_version": APP_VERSION,
        "database": s.database_url.split(":", 1)[0],
        "gemini": {"configured": gem.enabled, "model": s.gemini_model, "embedding_model": s.gemini_embedding_model,
                   "thinking_level": s.gemini_thinking_level, "max_retries": s.gemini_max_retries},
        "retrieval": {"vector_backend": _vector_backend(), "mode_when_gemini_unavailable": "LOCAL_FALLBACK"},
        "limits": {"max_upload_mb": s.max_upload_mb, "allowed_extensions": sorted(ALLOWED_EXT),
                   "token_minutes": s.access_token_expire_minutes},
        "calibration": {"min_samples": s.calibration_min_samples, "min_per_class": s.calibration_min_per_class,
                        "cv_folds": s.calibration_cv_folds},
        "policies": {"total": db.query(Policy).count(), "enabled": db.query(Policy).filter(Policy.enabled.is_(True)).count()},
    }


def _timed(name: str, model: str, fn) -> dict:
    t0 = time.perf_counter()
    try:
        res = fn()
        extra = res if isinstance(res, dict) else {}  # only dict results (e.g. token usage) are merged into the report
        return {"name": name, "model": model, "ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000), "error": None, **extra}
    except GeminiUnavailable as e:
        return {"name": name, "model": model, "ok": False, "latency_ms": round((time.perf_counter() - t0) * 1000), "error": str(e)}


@router.post("/gemini-test")
def gemini_test(_: User = Depends(require_roles("admin"))):
    """Makes two tiny real calls (embedding + structured generation) so an admin can see whether Gemini works right now."""
    gem, s = get_gemini(), get_settings()
    if not gem.enabled:
        return {"configured": False, "ok": False, "checks": [], "message": "GEMINI_API_KEY is empty. The app runs in deterministic mode."}

    def gen():
        _, usage = gem.generate_json("Reply with ok set to true.", Ping)
        return {"tokens": usage.prompt_tokens + usage.output_tokens, "cost_usd": usage.cost_usd}

    checks = [_timed("embedding", s.gemini_embedding_model, lambda: gem.embed(["connection test"], task="RETRIEVAL_QUERY")),
              _timed("structured generation", s.gemini_model, gen)]
    ok = all(c["ok"] for c in checks)
    return {"configured": True, "ok": ok, "checks": checks,
            "message": "Gemini is reachable." if ok else "At least one Gemini call failed; the app falls back to deterministic mode for that feature."}
