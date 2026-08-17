from __future__ import annotations

import time

import httpx
import numpy as np

from app.core.config import get_settings

_MODEL_TTL = 30.0
_model_cache: tuple[float, bool] | None = None


def model_available() -> bool:
    global _model_cache
    now = time.monotonic()
    if _model_cache and now - _model_cache[0] < _MODEL_TTL:
        return _model_cache[1]
    settings = get_settings()
    wanted = settings.ollama_embed_model.split(":")[0]
    url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.get(url)
            if response.status_code >= 400:
                _model_cache = (now, False)
                return False
            names = [str((m or {}).get("name") or "") for m in (response.json() or {}).get("models", [])]
            ok = any(name.split(":")[0] == wanted for name in names)
            _model_cache = (now, ok)
            return ok
    except Exception:
        _model_cache = (now, False)
        return False


def embed_query(text: str) -> np.ndarray | None:
    return _one(f"search_query: {(text or '').strip()}")


def embed_documents(texts: list[str]) -> list[np.ndarray] | None:
    if not texts:
        return []
    prompts = [f"search_document: {(t or '')[:2000]}" for t in texts]
    return _many(prompts)


def _one(prompt: str) -> np.ndarray | None:
    rows = _many([prompt])
    return rows[0] if rows else None


def _many(prompts: list[str]) -> list[np.ndarray] | None:
    settings = get_settings()
    if not prompts:
        return []
    out: list[np.ndarray] = []
    for start in range(0, len(prompts), 8):
        batch = prompts[start : start + 8]
        vectors = _request(settings, batch)
        if vectors is None or len(vectors) != len(batch):
            return None
        out.extend(vectors)
    return out


def _request(settings, prompts: list[str]) -> list[np.ndarray] | None:
    base = settings.ollama_base_url.rstrip("/")
    try:
        with httpx.Client(timeout=min(settings.ollama_timeout, 60)) as client:
            response = client.post(
                f"{base}/api/embed",
                json={"model": settings.ollama_embed_model, "input": prompts},
            )
            if response.status_code >= 400:
                rows = []
                for prompt in prompts:
                    legacy = client.post(
                        f"{base}/api/embeddings",
                        json={"model": settings.ollama_embed_model, "prompt": prompt},
                    )
                    if legacy.status_code >= 400:
                        return None
                    raw = (legacy.json() or {}).get("embedding")
                    if not raw:
                        return None
                    rows.append(_as_vector(raw))
                return rows
            data = response.json() or {}
            rows = data.get("embeddings") or []
            if len(rows) != len(prompts):
                return None
            return [_as_vector(row) for row in rows]
    except Exception:
        return None


def _as_vector(raw) -> np.ndarray:
    vec = np.asarray(raw, dtype=np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return vec
