from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class OllamaGenerateResult:
    text: str
    model: str
    raw: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and bool((self.text or "").strip())


def sanitize_ai_text(text: str) -> str:
    """Strip common local-LLM degeneration artifacts (e.g. @@@@@@@ runs)."""
    if not text:
        return ""
    cleaned = text.replace("\x00", "")
    # Collapse long runs of the same non-word punctuation/symbol
    cleaned = re.sub(r"([^\w\s])\1{4,}", r"\1\1\1", cleaned)
    cleaned = re.sub(r"@{3,}", "", cleaned)
    cleaned = re.sub(r"[^\S\n]{3,}", "  ", cleaned)
    # Drop trailing garbage lines that are mostly symbols
    lines = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        symbol_ratio = sum(1 for ch in stripped if not ch.isalnum() and not ch.isspace()) / max(len(stripped), 1)
        if symbol_ratio > 0.6 and len(stripped) > 8:
            continue
        lines.append(line)
    cleaned = "\n".join(lines).strip()
    # If model trailed off mid-sentence with symbols, cut at last clean sentence end
    if cleaned and cleaned[-1] not in ".!?\":)":
        for sep in (". ", ".\n", "? ", "!\n"):
            idx = cleaned.rfind(sep)
            if idx > 80:
                cleaned = cleaned[: idx + 1].strip()
                break
    return cleaned.strip()


class OllamaService:
    """Thin client for the local Ollama HTTP API. Do not call Ollama elsewhere."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def base_url(self) -> str:
        return self.settings.ollama_base_url.rstrip("/")

    def is_configured(self) -> bool:
        return bool(self.settings.ai_enabled and self.settings.ollama_base_url and self.settings.ollama_model)

    async def health(self) -> dict[str, Any]:
        if not self.settings.ai_enabled:
            return {"ok": False, "reason": "AI disabled"}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                models = [m.get("name") for m in r.json().get("models", [])]
                return {
                    "ok": True,
                    "base_url": self.base_url,
                    "configured_model": self.settings.ollama_model,
                    "available_models": models,
                }
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ollama health check failed: %s", exc)
            return {"ok": False, "reason": str(exc), "base_url": self.base_url}

    async def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        num_ctx: int | None = None,
        num_predict: int | None = None,
    ) -> OllamaGenerateResult:
        if not self.settings.ai_enabled:
            return OllamaGenerateResult(
                text="",
                model=model or self.settings.ollama_model,
                error="MedCore AI is currently disabled.",
            )

        use_model = model or self.settings.ollama_model
        options = {
            "temperature": temperature if temperature is not None else self.settings.ollama_temperature,
            "num_ctx": num_ctx if num_ctx is not None else self.settings.ollama_num_ctx,
            "num_predict": num_predict if num_predict is not None else self.settings.ollama_num_predict,
            "repeat_penalty": 1.18,
            "top_p": 0.9,
            "top_k": 40,
        }
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        # Prefer /api/chat for instruction-tuned models (cleaner completions than /api/generate)
        payload: dict[str, Any] = {
            "model": use_model,
            "messages": messages,
            "stream": False,
            "options": options,
        }

        try:
            async with httpx.AsyncClient(timeout=float(self.settings.ollama_timeout)) as client:
                r = await client.post(f"{self.base_url}/api/chat", json=payload)
                if r.status_code >= 400:
                    # Fallback to generate for older Ollama builds
                    gen_payload = {
                        "model": use_model,
                        "prompt": prompt,
                        "stream": False,
                        "options": options,
                    }
                    if system:
                        gen_payload["system"] = system
                    r = await client.post(f"{self.base_url}/api/generate", json=gen_payload)
                    if r.status_code >= 400:
                        return OllamaGenerateResult(
                            text="",
                            model=use_model,
                            error=f"Ollama error ({r.status_code}): {r.text[:500]}",
                            raw={"status_code": r.status_code},
                        )
                    data = r.json()
                    text = sanitize_ai_text((data.get("response") or "").strip())
                    return OllamaGenerateResult(text=text, model=data.get("model") or use_model, raw=data)

                data = r.json()
                message = data.get("message") or {}
                text = sanitize_ai_text((message.get("content") or data.get("response") or "").strip())
                if not text:
                    return OllamaGenerateResult(
                        text="",
                        model=data.get("model") or use_model,
                        error="MedCore AI returned an empty response. Please try again.",
                        raw=data,
                    )
                return OllamaGenerateResult(
                    text=text,
                    model=data.get("model") or use_model,
                    raw=data,
                )
        except httpx.TimeoutException:
            return OllamaGenerateResult(
                text="",
                model=use_model,
                error="MedCore AI timed out waiting for the local model. Please try again.",
            )
        except httpx.ConnectError:
            return OllamaGenerateResult(
                text="",
                model=use_model,
                error=(
                    "MedCore AI is currently unavailable (cannot reach Ollama). "
                    "Your ticketing system is still fully operational."
                ),
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Ollama generate failed")
            return OllamaGenerateResult(text="", model=use_model, error=f"MedCore AI error: {exc}")
