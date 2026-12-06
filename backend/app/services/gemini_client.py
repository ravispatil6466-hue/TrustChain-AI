"""Thin wrapper over the google-genai SDK. Every failure becomes GeminiUnavailable so callers can fall back
explicitly; nothing here ever fabricates a response."""
import logging
import re
import time
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings

log = logging.getLogger("trustchain.gemini")


class GeminiUnavailable(Exception):
    pass


RETRYABLE_CODES = {429, 500, 502, 503, 504}


@dataclass
class GeminiUsage:
    prompt_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class GeminiService:
    def __init__(self, settings: Settings | None = None, client=None):
        self.settings = settings or get_settings()
        self._client = client  # injectable for tests

    @property
    def enabled(self) -> bool:
        return bool(self.settings.gemini_api_key) or self._client is not None

    def _get_client(self):
        if self._client is None:
            if not self.settings.gemini_api_key:
                raise GeminiUnavailable("Gemini not configured (GEMINI_API_KEY is empty)")
            try:
                from google import genai
                from google.genai import types

                self._client = genai.Client(
                    api_key=self.settings.gemini_api_key,
                    http_options=types.HttpOptions(timeout=self.settings.gemini_timeout_seconds * 1000),
                )
            except Exception as e:
                raise GeminiUnavailable(self._safe(e)) from e
        return self._client

    def _safe(self, e: Exception) -> str:
        msg = f"{type(e).__name__}: {e}"
        key = self.settings.gemini_api_key
        if key:
            msg = msg.replace(key, "***")
        return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "***", msg)[:300]

    def _with_retry(self, fn):
        """Retry transient Google errors (429/5xx) with exponential backoff. Other errors fail immediately."""
        attempts = self.settings.gemini_max_retries + 1
        for i in range(attempts):
            try:
                return fn()
            except Exception as e:
                code = getattr(e, "code", None)
                if code in RETRYABLE_CODES and i < attempts - 1:
                    delay = self.settings.gemini_retry_base_seconds * (3 ** i)
                    log.warning("Gemini transient error %s; retry %s/%s in %.1fs", code, i + 1, attempts - 1, delay)
                    time.sleep(delay)
                    continue
                raise

    def embed(self, texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
        from google.genai import types

        client = self._get_client()
        out: list[list[float]] = []
        try:
            for i in range(0, len(texts), 50):
                resp = self._with_retry(lambda batch=texts[i:i + 50]: client.models.embed_content(
                    model=self.settings.gemini_embedding_model, contents=batch,
                    config=types.EmbedContentConfig(task_type=task, output_dimensionality=self.settings.gemini_embedding_dims)))
                out += [list(e.values) for e in resp.embeddings]
        except Exception as e:
            raise GeminiUnavailable(self._safe(e)) from e
        if len(out) != len(texts) or any(not v for v in out):
            raise GeminiUnavailable("Embedding response was incomplete")
        return out

    def generate_json(self, prompt: str, schema: type[BaseModel]) -> tuple[BaseModel, GeminiUsage]:
        from google.genai import types

        client = self._get_client()
        s = self.settings
        try:
            resp = self._with_retry(lambda: client.models.generate_content(
                model=s.gemini_model, contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=schema, temperature=0,
                    thinking_config=types.ThinkingConfig(thinking_level=s.gemini_thinking_level),
                ),
            ))
        except Exception as e:
            raise GeminiUnavailable(self._safe(e)) from e
        try:
            parsed = resp.parsed if isinstance(getattr(resp, "parsed", None), schema) else schema.model_validate_json(resp.text)
        except (ValidationError, ValueError, TypeError) as e:
            raise GeminiUnavailable(f"Gemini returned output that failed schema validation: {type(e).__name__}") from e
        um = getattr(resp, "usage_metadata", None)
        pt = int(getattr(um, "prompt_token_count", 0) or 0)
        ot = int(getattr(um, "candidates_token_count", 0) or 0) + int(getattr(um, "thoughts_token_count", 0) or 0)
        cost = pt / 1e6 * s.gemini_input_cost_per_m + ot / 1e6 * s.gemini_output_cost_per_m
        return parsed, GeminiUsage(pt, ot, round(cost, 6))


_service: GeminiService | None = None


def get_gemini() -> GeminiService:
    global _service
    if _service is None:
        _service = GeminiService()
    return _service


def set_gemini(service: GeminiService | None) -> None:
    global _service
    _service = service
