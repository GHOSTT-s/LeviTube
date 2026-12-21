"""Local AI engine integrating with Ollama for offline model inference."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

import httpx

from app.config import settings
from app.models import OllamaStatusResponse

logger = logging.getLogger(__name__)

PREFERRED_MODEL_PREFIXES = (
    "qwen2.5:3b",
    "llama3.2:3b",
    "qwen2.5:7b",
    "llama3.1:8b",
    "mistral",
    "gemma2",
)


class AIEngineError(RuntimeError):
    """Raised when Ollama is unreachable, missing models, or returns invalid output."""


def _pick_recommended(models: list[str]) -> str | None:
    if not models:
        return None
    for prefix in PREFERRED_MODEL_PREFIXES:
        for name in models:
            if name == prefix or name.startswith(prefix):
                return name
    return models[0]


def get_ollama_status(base_url: str | None = None) -> OllamaStatusResponse:
    url = (base_url or settings.ollama_base_url).rstrip("/")
    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(f"{url}/api/tags")
            resp.raise_for_status()
            payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
            return OllamaStatusResponse(
                available=True,
                base_url=url,
                models=models,
                recommended_model=_pick_recommended(models),
                error=None if models else "Ollama is running but no models are installed. Run: ollama pull qwen2.5:3b",
            )
    except httpx.HTTPError as exc:
        return OllamaStatusResponse(
            available=False,
            base_url=url,
            models=[],
            recommended_model=None,
            error=f"Cannot connect to Ollama at {url}. Start Ollama locally to generate scripts. ({exc})",
        )
    except ValueError as exc:
        return OllamaStatusResponse(
            available=False,
            base_url=url,
            models=[],
            recommended_model=None,
            error=f"Unexpected response from Ollama at {url}: {exc}",
        )


def ensure_model_available(requested_model: str | None = None, base_url: str | None = None) -> str:
    status = get_ollama_status(base_url)
    if not status.available:
        raise AIEngineError(status.error or "Ollama is not reachable.")
    if not status.models:
        raise AIEngineError(
            "No local Ollama models are installed. Pull a CPU-friendly model first, e.g.: ollama pull qwen2.5:3b"
        )
    if not requested_model:
        assert status.recommended_model is not None
        return status.recommended_model

    for name in status.models:
        if name == requested_model or name == f"{requested_model}:latest":
            return name
    raise AIEngineError(
        f"Requested model '{requested_model}' is not installed in Ollama. "
        f"Available models: {', '.join(status.models)}"
    )


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    raise AIEngineError("Local AI model returned non-JSON output. Try regenerating or switching models.")


def generate_json(
    model: str,
    system_prompt: str,
    user_prompt: str,
    *,
    base_url: str | None = None,
    timeout_sec: float = 180.0,
    max_retries: int = 2,
) -> dict[str, Any]:
    url = (base_url or settings.ollama_base_url).rstrip("/")
    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.4,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    last_error: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            with httpx.Client(timeout=timeout_sec) as client:
                resp = client.post(f"{url}/api/chat", json=payload)
                resp.raise_for_status()
                body = resp.json()
                content = body.get("message", {}).get("content", "")
                if not content:
                    raise AIEngineError("Ollama returned an empty response.")
                return _extract_json_object(content)
        except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.RequestError) as exc:
            last_error = exc
            logger.warning("Ollama generation attempt %d/%d failed: %s", attempt, max_retries, exc)
            if attempt < max_retries:
                time.sleep(1.5 * attempt)

    raise AIEngineError(
        f"Ollama generation failed after {max_retries} attempt(s) using model '{model}': {last_error}"
    )
