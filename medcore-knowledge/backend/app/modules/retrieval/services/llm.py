from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.shared.services import runtime

log = logging.getLogger("medcore.knowledge.llm")
_last_error: str | None = None

# llama3.2:latest is ~3B and crawls on CPU. Prefer these when the default is still set.
FAST_LOCAL = ("qwen2.5:1.5b", "llama3.2:1b")
LEGACY_DEFAULTS = {"llama3.2:latest", "llama3.2:3b"}


def last_error() -> str | None:
    return _last_error


def _config() -> tuple[str, str, int]:
    db = SessionLocal()
    try:
        return runtime.ollama_base_url(db), runtime.ollama_model(db), get_settings().ollama_timeout
    finally:
        db.close()


def _tags(base: str) -> list[str]:
    try:
        with httpx.Client(timeout=4.0) as client:
            tags = client.get(f"{base.rstrip('/')}/api/tags")
            if tags.status_code != 200:
                return []
            return [m.get("name") for m in (tags.json() or {}).get("models") or [] if m.get("name")]
    except Exception:
        return []


def _fast_installed(names: list[str], exclude: str | None = None) -> str | None:
    for candidate in FAST_LOCAL:
        if candidate == exclude:
            continue
        if candidate in names:
            return candidate
    return None


def adopt_fast_default() -> str:
    """Replace the old 3B default with a small local model so Ask can finish on CPU."""
    db = SessionLocal()
    try:
        base = runtime.ollama_base_url(db)
        current = runtime.ollama_model(db)
        if current not in LEGACY_DEFAULTS:
            return current
        names = _tags(base)
        nxt = _fast_installed(names)
        if not nxt:
            return current
        runtime.persist(db, "ollama_model", nxt)
        db.commit()
        log.info("Ask model switched from %s to %s so answers finish on CPU", current, nxt)
        return nxt
    except Exception as exc:
        log.warning("Could not adopt a faster Ask model: %s", exc)
        return runtime.ollama_model(db)
    finally:
        db.close()


def available(base_url: str | None = None) -> bool:
    url = f"{(base_url or _config()[0]).rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=3.0) as client:
            return client.get(url).status_code == 200
    except Exception:
        return False


def status() -> dict:
    settings = get_settings()
    db = SessionLocal()
    try:
        base = runtime.ollama_base_url(db)
        model = runtime.ollama_model(db)
    finally:
        db.close()
    models: list[str] = []
    loaded: list[str] = []
    online = False
    try:
        with httpx.Client(timeout=4.0) as client:
            tags = client.get(f"{base}/api/tags")
            if tags.status_code == 200:
                online = True
                models = [m.get("name") for m in (tags.json() or {}).get("models") or [] if m.get("name")]
            ps = client.get(f"{base}/api/ps")
            if ps.status_code == 200:
                loaded = [m.get("name") for m in (ps.json() or {}).get("models") or [] if m.get("name")]
    except Exception:
        online = False
    return {
        "llm": online,
        "online": online,
        "base_url": base,
        "model": model,
        "models": models,
        "loaded": loaded,
        "semantic": False,
        "embed_model": settings.ollama_embed_model,
        "warm": any(model == name or name.startswith(f"{model}") for name in loaded),
    }


def _chat_once(base: str, model: str, timeout: int, system: str, user: str) -> str | None:
    global _last_error
    url = f"{base.rstrip('/')}/api/chat"
    try:
        with httpx.Client(timeout=max(timeout, 90)) as client:
            response = client.post(
                url,
                json={
                    "model": model,
                    "stream": False,
                    "keep_alive": "30m",
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "options": {"temperature": 0.1, "num_predict": 280, "num_ctx": 2048},
                },
            )
            if response.status_code >= 400:
                try:
                    detail = (response.json() or {}).get("error")
                except Exception:
                    detail = None
                _last_error = detail or f"Ollama HTTP {response.status_code}"
                log.warning("Ollama chat failed for %s: %s", model, _last_error)
                return None
            data = response.json() or {}
            content = ((data.get("message") or {}).get("content") or "").strip()
            if not content:
                _last_error = "Ollama returned an empty answer"
                return None
            _last_error = None
            return content
    except httpx.TimeoutException:
        _last_error = f"{model} timed out on this machine. Switch to qwen2.5:1.5b or llama3.2:1b in Governance."
        log.warning("Ollama chat timed out for %s", model)
        return None
    except Exception as exc:
        _last_error = f"Ollama is unreachable ({exc.__class__.__name__}). Is it running?"
        log.warning("Ollama chat error: %s", exc)
        return None


def chat(system: str, user: str) -> str | None:
    global _last_error
    _last_error = None
    base, model, timeout = _config()
    text = _chat_once(base, model, timeout, system, user)
    if text:
        return text
    timed_out = bool(_last_error and "timed out" in _last_error.lower())
    if not timed_out:
        return None
    fallback = _fast_installed(_tags(base), exclude=model)
    if not fallback:
        return None
    log.warning("Retrying Ask with %s after %s timed out", fallback, model)
    return _chat_once(base, fallback, timeout, system, user)


def preload() -> dict:
    adopt_fast_default()
    base, model, _ = _config()
    try:
        with httpx.Client(timeout=90) as client:
            response = client.post(
                f"{base}/api/generate",
                json={"model": model, "prompt": "", "stream": False, "keep_alive": "30m"},
            )
            ok = response.status_code < 400
            return {"ok": ok, "model": model, "status": "warm" if ok else (response.text[:200] or "failed")}
    except Exception as exc:
        return {"ok": False, "model": model, "status": str(exc)[:200]}
