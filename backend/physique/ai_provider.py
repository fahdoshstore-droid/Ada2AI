"""
Ada2Physique AI provider -- reuses the Ada2AI ai-provider pattern.

Selection (env-driven, automatic fallback, no manual config):
  1. Anthropic Claude (ANTHROPIC_API_KEY present) -> primary
  2. OpenAI (OPENAI_API_KEY present)              -> fallback

Error policy:
  - If the primary provider fails, the real provider error is preserved
    and propagated to the caller -- it is NEVER replaced by a fallback
    connection error.
  - Fallback is only attempted when the fallback provider is explicitly
    configured (key must be present).
  - If both providers fail, the PRIMARY error is raised (not the fallback).
  - No API keys, tokens, or secrets are ever included in error messages
    or log output.

Gemini Vision is reserved for Phase 2/3 image tasks.
"""
from __future__ import annotations
import json
import logging
from dataclasses import dataclass
from typing import Optional

import httpx

from .config import get_settings

logger = logging.getLogger("ada2physique.ai")


@dataclass
class AIResult:
    text: str
    model: str
    tokens: int = 0


@dataclass(frozen=True)
class ImageInput:
    media_type: str
    data: str  # base64-encoded image bytes


class ProviderError(Exception):
    """Raised when an AI provider returns an error.

    Carries sanitized, non-secret details so callers can surface the
    real failure to the user instead of a generic message.
    """
    def __init__(self, provider: str, status_code: int, error_type: str, message: str):
        self.provider = provider
        self.status_code = status_code
        self.error_type = error_type
        self.message = message
        super().__init__(f"{provider} {error_type} ({status_code}): {message}")


def _sanitize(text: str, *secrets: str) -> str:
    """Remove any secret values that might appear in an error message."""
    for s in secrets:
        if s and len(s) > 8:
            text = text.replace(s, "***REDACTED***")
    return text


def _call_anthropic(prompt: str, system: str, settings) -> AIResult:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    body = {
        "model": settings.anthropic_model,
        "max_tokens": 2048,
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(url, headers=headers, json=body)
    if resp.status_code != 200:
        try:
            err_body = resp.json()
            err = err_body.get("error", {})
            etype = err.get("type", "unknown_error")
            emsg = err.get("message", f"HTTP {resp.status_code}")
        except Exception:
            etype = "unknown_error"
            emsg = f"HTTP {resp.status_code}"
        emsg = _sanitize(emsg, settings.anthropic_api_key)
        logger.error(
            "Anthropic API error: model=%s status=%d type=%s message=%s",
            settings.anthropic_model, resp.status_code, etype, emsg,
        )
        raise ProviderError("anthropic", resp.status_code, etype, emsg)
    data = resp.json()
    text = "".join(block.get("text", "") for block in data.get("content", []))
    usage = data.get("usage", {})
    return AIResult(text=text, model=data.get("model", settings.anthropic_model),
                    tokens=(usage.get("input_tokens", 0) + usage.get("output_tokens", 0)))


def _call_anthropic_vision(prompt: str, system: str, images: list[ImageInput], settings) -> AIResult:
    """Send text + base64 images to Anthropic's Messages API."""
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    content: list[dict] = []
    for image in images:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": image.media_type,
                "data": image.data,
            },
        })
    content.append({"type": "text", "text": prompt})
    body = {
        "model": settings.anthropic_model,
        "max_tokens": 2048,
        "system": system,
        "messages": [{"role": "user", "content": content}],
    }
    with httpx.Client(timeout=90.0) as client:
        resp = client.post(url, headers=headers, json=body)
    if resp.status_code != 200:
        try:
            err_body = resp.json()
            err = err_body.get("error", {})
            etype = err.get("type", "unknown_error")
            emsg = err.get("message", f"HTTP {resp.status_code}")
        except Exception:
            etype = "unknown_error"
            emsg = f"HTTP {resp.status_code}"
        emsg = _sanitize(emsg, settings.anthropic_api_key)
        logger.error(
            "Anthropic vision error: model=%s status=%d type=%s message=%s",
            settings.anthropic_model, resp.status_code, etype, emsg,
        )
        raise ProviderError("anthropic", resp.status_code, etype, emsg)
    data = resp.json()
    text = "".join(block.get("text", "") for block in data.get("content", []))
    usage = data.get("usage", {})
    return AIResult(
        text=text,
        model=data.get("model", settings.anthropic_model),
        tokens=(usage.get("input_tokens", 0) + usage.get("output_tokens", 0)),
    )


def analyze_image_json(
    prompt: str,
    system: str,
    schema_hint: str,
    images: list[ImageInput],
) -> tuple[dict, AIResult]:
    """Generate structured JSON from one or more images using the existing Anthropic provider."""
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise RuntimeError("No vision provider configured (set ANTHROPIC_API_KEY).")
    full_prompt = (
        f"{prompt}\n\n"
        f"Return ONLY a single valid JSON object (no markdown, no prose) matching:\n{schema_hint}"
    )
    result = _call_anthropic_vision(full_prompt, system, images, settings)
    text = result.text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    parsed = json.loads(text)
    return parsed, result


def _extract_openai_text(data: dict) -> str:
    if isinstance(data.get("output_text"), str):
        return data["output_text"]
    chunks: list[str] = []
    for item in data.get("output", []):
        for content in item.get("content", []):
            text = content.get("text")
            if isinstance(text, str):
                chunks.append(text)
    return "\n".join(chunks)


def _call_openai(prompt: str, system: str, settings) -> AIResult:
    url = f"{settings.openai_base_url.rstrip('/')}/responses"
    headers = {
        "authorization": f"Bearer {settings.openai_api_key}",
        "content-type": "application/json",
    }
    body = {
        "model": settings.openai_model,
        "instructions": system,
        "input": [
            {
                "role": "user",
                "content": [{"type": "input_text", "text": prompt}],
            }
        ],
        "max_output_tokens": 2048,
    }
    with httpx.Client(timeout=120.0) as client:
        resp = client.post(url, headers=headers, json=body)
    if resp.status_code != 200:
        try:
            err_body = resp.json()
            err = err_body.get("error", {})
            etype = err.get("type", "unknown_error")
            emsg = err.get("message", f"HTTP {resp.status_code}")
        except Exception:
            etype = "unknown_error"
            emsg = f"HTTP {resp.status_code}"
        emsg = _sanitize(emsg, settings.openai_api_key)
        logger.error(
            "OpenAI API error: model=%s status=%d type=%s message=%s",
            settings.openai_model, resp.status_code, etype, emsg,
        )
        raise ProviderError("openai", resp.status_code, etype, emsg)
    data = resp.json()
    usage = data.get("usage", {})
    return AIResult(text=_extract_openai_text(data),
                    model=data.get("model", settings.openai_model),
                    tokens=usage.get("total_tokens", 0))


def analyze_text(prompt: str, system: str = "You are an elite bodybuilding coach.") -> AIResult:
    """Generate a text completion, preferring Claude and falling back to OpenAI.

    Error handling:
      - If Anthropic fails, the real error is preserved.
      - Fallback to OpenAI is only attempted when OPENAI_API_KEY is set.
      - If both fail, the PRIMARY (Anthropic) error is raised.
      - If no fallback is configured, the PRIMARY error is raised directly.
    """
    settings = get_settings()
    primary_error: Exception | None = None

    # --- Primary: Anthropic ---
    if settings.anthropic_api_key:
        try:
            return _call_anthropic(prompt, system, settings)
        except ProviderError as exc:
            primary_error = exc
            logger.warning(
                "Anthropic call failed: %s. Checking for fallback provider.",
                exc,
            )
        except Exception as exc:
            primary_error = exc
            logger.warning(
                "Anthropic call failed (unexpected %s): %s. Checking for fallback provider.",
                type(exc).__name__, exc,
            )

    # --- Fallback: OpenAI (only if explicitly configured) ---
    if settings.openai_api_key:
        try:
            return _call_openai(prompt, system, settings)
        except Exception as fallback_exc:
            logger.warning("OpenAI fallback also failed: %s", fallback_exc)
            # Raise the PRIMARY error, not the fallback error,
            # so the user sees the real Anthropic failure.
            if primary_error:
                raise primary_error from fallback_exc
            raise

    # --- No fallback available ---
    if primary_error:
        raise primary_error
    raise RuntimeError(
        "No AI provider configured (set ANTHROPIC_API_KEY or OPENAI_API_KEY)."
    )


def analyze_json(prompt: str, system: str, schema_hint: str) -> tuple[dict, AIResult]:
    """Generate structured JSON. Instructs the model to return strict JSON and parses it."""
    full_prompt = (
        f"{prompt}\n\n"
        f"Return ONLY a single valid JSON object (no markdown, no prose) matching:\n{schema_hint}"
    )
    result = analyze_text(full_prompt, system)
    text = result.text.strip()
    # Tolerate accidental code fences.
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    parsed = json.loads(text)
    return parsed, result


def get_provider_status() -> dict:
    settings = get_settings()
    return {
        "primary": "anthropic" if settings.anthropic_api_key else None,
        "fallback": "openai" if settings.openai_api_key else None,
        "model": settings.anthropic_api_key and settings.anthropic_model or settings.openai_model,
        "gemini": bool(settings.gemini_api_key),
    }
