import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.models  # noqa: F401  (register tables)
from app.api import analytics, audit, auth, dashboard, decisions, documents, evidence, outcomes, policies, reviews, settings as settings_api, users
from app.core.config import DEFAULT_SECRET, get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.migrate import add_missing_columns, backfill
from app.core.errors import AppError

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("trustchain")


@asynccontextmanager
async def lifespan(_: FastAPI):
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite:///"):
        Path(settings.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    add_missing_columns(engine)
    from app.services.policy_service import seed_defaults
    with SessionLocal() as db:
        backfill(db)
        seed_defaults(db)
    if settings.secret_key == DEFAULT_SECRET:
        log.warning("SECRET_KEY is the default value. Set a strong one in .env before deploying.")
    yield


app = FastAPI(title="TrustChain AI", version="0.4.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(AppError)
async def app_error_handler(_: Request, exc: AppError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code, **exc.extra})


@app.exception_handler(Exception)
async def unhandled(_: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error", "code": "internal_error"})


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok"}


for r in (auth.router, users.router, documents.router, evidence.router, decisions.router, policies.router, reviews.router,
          outcomes.router, audit.router, analytics.router, dashboard.router, settings_api.router):
    app.include_router(r)
