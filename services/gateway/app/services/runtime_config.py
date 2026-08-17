"""Live connector + Ollama settings.

.env is the first-boot default. Admins change URLs on the Systems screen; those
values live in the database and apply without restarting the gateway.
"""

from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.identity import ConnectedSystem, GatewaySetting

_urls: dict[str, str] = {}
_settings: dict[str, str] = {}

SYSTEM_CATALOG: dict[str, dict] = {
    "ticketing": {
        "name": "Hospital Ticketing",
        "short": "Ticketing",
        "placeholder": "http://127.0.0.1:8006",
        "health_path": "/health",
        "connector_ready": True,
        "hint": "The Ticketing application (obsolete/backend), not this gateway. Default port 8006.",
        "description": "Create, track, and resolve ICT & operational support tickets.",
        "accent": "#0f766e",
        "capabilities": [
            "Get my tickets",
            "Search tickets",
            "Ticket statistics",
            "Users and departments",
            "Create / assign / resolve",
        ],
    },
    "hms": {
        "name": "Hospital Management",
        "short": "HMS",
        "placeholder": "http://127.0.0.1:8010",
        "health_path": "/health",
        "connector_ready": True,
        "hint": "The Hospital Management System API, not this gateway. Default port 8010.",
        "description": "Staff, patients, wards, claims, and hospital operations.",
        "accent": "#0369a1",
        "capabilities": [
            "Staff and user roster",
            "Main HMS claims",
            "Imported GHIMS XML batches",
            "Search patients",
        ],
    },
    "knowledge": {
        "name": "Knowledge",
        "short": "Knowledge",
        "placeholder": "http://127.0.0.1:8011",
        "health_path": "/health",
        "connector_ready": True,
        "hint": "The Knowledge application. Default port 8011. MedCore AI never opens its database.",
        "description": "Approved SOPs, policies, meetings, and institutional documents.",
        "accent": "#b45309",
        "capabilities": [
            "Search SOPs and policies",
            "Ask a grounded question",
            "My drafts and approval inbox",
            "Meetings and attendance",
            "Compose / submit / approve",
        ],
    },
    "claimit": {
        "name": "ClaimIT",
        "short": "ClaimIT",
        "placeholder": "http://127.0.0.1:8012",
        "health_path": "/health",
        "connector_ready": False,
        "hint": "Save the URL now so MedCore AI can reach ClaimIT once that connector ships.",
        "description": "Insurance claims processing as a standalone application.",
        "accent": "#7c3aed",
        "capabilities": ["Search claims", "Claim status", "Claim errors"],
    },
}


def load(db: Session) -> None:
    _urls.clear()
    _settings.clear()
    for row in db.query(ConnectedSystem).all():
        _urls[row.system_id] = (row.base_url or "").rstrip("/")
    for row in db.query(GatewaySetting).all():
        _settings[row.key] = row.value or ""


def system_url(system_id: str) -> str:
    url = (_urls.get(system_id) or "").rstrip("/")
    if url:
        return url
    settings = get_settings()
    if system_id == "ticketing":
        return settings.ticketing_base_url.rstrip("/")
    if system_id == "hms":
        return (settings.hms_base_url or "").rstrip("/")
    if system_id == "knowledge":
        return (settings.knowledge_base_url or "").rstrip("/")
    if system_id == "claimit":
        return (settings.claimit_base_url or "").rstrip("/")
    return ""


def set_system_url(system_id: str, url: str) -> None:
    _urls[system_id] = (url or "").rstrip("/")


def setting(key: str, default: str = "") -> str:
    return _settings.get(key) or default


def set_setting(key: str, value: str) -> None:
    _settings[key] = value or ""


def ollama_base_url() -> str:
    return setting("ollama_base_url") or get_settings().ollama_base_url.rstrip("/")


def ollama_model() -> str:
    return setting("ollama_model") or get_settings().ollama_model


def persist_setting(db: Session, key: str, value: str) -> None:
    row = db.query(GatewaySetting).filter(GatewaySetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(GatewaySetting(key=key, value=value))
    set_setting(key, value)
    db.commit()


def normalize_http_url(url: str) -> str:
    raw = (url or "").strip().rstrip("/")
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter a full URL like http://127.0.0.1:8006")
    return raw
