"""Ollama chat client — local LLM brain for MedCore AI."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings
from app.services import runtime_config


class OllamaError(RuntimeError):
    pass


async def chat(
    messages: list[dict[str, Any]],
    *,
    tools: list[dict[str, Any]] | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    payload: dict[str, Any] = {
        "model": model or runtime_config.ollama_model(),
        "messages": messages,
        "stream": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {
            "temperature": settings.ollama_temperature,
            "num_ctx": settings.ollama_num_ctx,
            "num_predict": settings.ollama_num_predict,
        },
    }
    if tools:
        payload["tools"] = tools

    url = f"{runtime_config.ollama_base_url().rstrip('/')}/api/chat"
    try:
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
            r = await client.post(url, json=payload)
            data = r.json() if r.content else {}
            if r.status_code >= 400:
                raise OllamaError(data.get("error") or f"Ollama HTTP {r.status_code}")
            if data.get("error"):
                raise OllamaError(str(data["error"]))
            return data.get("message") or {}
    except httpx.HTTPError as exc:
        raise OllamaError(f"Ollama unreachable ({exc.__class__.__name__}). Is ollama running?") from exc


async def preload() -> bool:
    """Load the model into GPU/CPU memory so the first user turn is not a cold start."""
    settings = get_settings()
    url = f"{runtime_config.ollama_base_url().rstrip('/')}/api/generate"
    try:
        async with httpx.AsyncClient(timeout=settings.ollama_timeout_seconds) as client:
            r = await client.post(
                url,
                json={
                    "model": runtime_config.ollama_model(),
                    "prompt": "",
                    "stream": False,
                    "keep_alive": settings.ollama_keep_alive,
                },
            )
            return r.status_code == 200
    except Exception:
        return False


async def list_models() -> list[str]:
    url = f"{runtime_config.ollama_base_url().rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(url)
            if r.status_code != 200:
                return []
            data = r.json() or {}
            return [m.get("name") for m in data.get("models") or [] if m.get("name")]
    except Exception:
        return []


def _processor_label(size: int | None, size_vram: int | None) -> str:
    if not size or size <= 0:
        return "unknown"
    vram = size_vram or 0
    pct = round(100 * vram / size)
    if pct >= 95:
        return "100% GPU"
    if pct <= 5:
        return "100% CPU"
    return f"{100 - pct}% CPU / {pct}% GPU"


async def running_models() -> list[dict[str, Any]]:
    url = f"{runtime_config.ollama_base_url().rstrip('/')}/api/ps"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(url)
            if r.status_code != 200:
                return []
            data = r.json() or {}
            out: list[dict[str, Any]] = []
            for m in data.get("models") or []:
                size = m.get("size") or 0
                vram = m.get("size_vram") or 0
                out.append(
                    {
                        "name": m.get("name") or m.get("model"),
                        "processor": _processor_label(size, vram),
                        "size_vram": vram,
                    }
                )
            return out
    except Exception:
        return []


async def status() -> dict[str, Any]:
    models = await list_models()
    loaded = await running_models()
    online = bool(models) or bool(loaded)
    processor = loaded[0]["processor"] if loaded else ("idle" if online else "offline")
    return {
        "base_url": runtime_config.ollama_base_url(),
        "model": runtime_config.ollama_model(),
        "status": "online" if online else "offline",
        "models": models,
        "loaded": loaded,
        "processor": processor,
    }
