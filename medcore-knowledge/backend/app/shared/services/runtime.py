from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.shared.models.setting import KnowledgeSetting

KEYS = ("ollama_base_url", "ollama_model")


def get_value(db: Session | None, key: str, fallback: str) -> str:
    if db is None:
        return fallback
    row = db.query(KnowledgeSetting).filter(KnowledgeSetting.key == key).first()
    if not row or not row.value:
        return fallback
    return row.value.strip() or fallback


def ollama_base_url(db: Session | None = None) -> str:
    return get_value(db, "ollama_base_url", get_settings().ollama_base_url).rstrip("/")


def ollama_model(db: Session | None = None) -> str:
    return get_value(db, "ollama_model", get_settings().ollama_model)


def persist(db: Session, key: str, value: str) -> None:
    row = db.query(KnowledgeSetting).filter(KnowledgeSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(KnowledgeSetting(key=key, value=value))
