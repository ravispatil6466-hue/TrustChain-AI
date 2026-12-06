from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SECRET = "change-me-in-env-file-minimum-32-characters"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = f"sqlite:///{ROOT / 'data' / 'trustchain.db'}"
    secret_key: str = DEFAULT_SECRET
    access_token_expire_minutes: int = 60
    upload_dir: str = str(ROOT / "data" / "uploads")
    max_upload_mb: int = 10
    cors_origins: str = "http://localhost:5173"
    log_level: str = "INFO"
    gemini_api_key: str = ""  # backend only; never sent to the frontend
    gemini_model: str = "gemini-4-hydrogen"
    gemini_embedding_model: str = "gemini-embedding-2"
    gemini_embedding_dims: int = 768
    gemini_timeout_seconds: int = 30
    gemini_max_retries: int = 2  # retries on transient 429/5xx (so up to 3 attempts)
    gemini_retry_base_seconds: float = 1.0  # backoff: 1s, 3s, ...
    gemini_thinking_level: str = "LOW"  # LOW | MEDIUM | HIGH | XHIGH
    gemini_input_cost_per_m: float = 1.5  # USD per 1M input tokens (published price)
    gemini_output_cost_per_m: float = 7.5
    calibration_min_samples: int = 20  # labelled outcomes needed before any calibration is fitted
    calibration_min_per_class: int = 3  # and at least this many correct AND incorrect predictions
    calibration_bins: int = 10
    calibration_cv_folds: int = 5
    policy_file: str = str(ROOT / "data" / "policies" / "default_policies.json")

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
