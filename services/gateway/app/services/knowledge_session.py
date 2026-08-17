"""Per-user Knowledge sessions.

MedCore AI does not own documents or Knowledge permissions. When a user signs in we
sign in to Knowledge with the same credentials and keep that app's token in memory
for the session. Passwords are never stored.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.services import runtime_config

_SESSIONS: dict[int, dict[str, Any]] = {}


def _base() -> str:
    return runtime_config.system_url("knowledge")


async def sign_in(user_id: int, username: str, password: str) -> bool:
    """Exchange the user's credentials for a Knowledge token. Never raises."""
    if not _base():
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(
                f"{_base()}/api/v1/auth/login/json",
                json={"username": username, "password": password},
            )
            if r.status_code != 200:
                return False
            tokens = r.json() or {}
            token = tokens.get("access_token")
            if not token:
                return False

            me = await client.get(
                f"{_base()}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            profile = me.json() if me.status_code == 200 else {}

        department = profile.get("department") if isinstance(profile.get("department"), dict) else {}
        _SESSIONS[user_id] = {
            "access_token": token,
            "refresh_token": tokens.get("refresh_token"),
            "knowledge_user_id": profile.get("id"),
            "username": profile.get("username") or username,
            "full_name": profile.get("full_name"),
            "permissions": set(profile.get("permissions") or []),
            "department_id": (department or {}).get("id") or profile.get("department_id"),
            "department_name": (department or {}).get("name"),
            "created_at": time.time(),
        }
        return True
    except Exception:
        return False


def get(user_id: int) -> dict[str, Any] | None:
    return _SESSIONS.get(user_id)


def token(user_id: int) -> str | None:
    session = _SESSIONS.get(user_id)
    return session.get("access_token") if session else None


def permissions(user_id: int) -> set[str]:
    session = _SESSIONS.get(user_id)
    return set(session.get("permissions") or []) if session else set()


def sign_out(user_id: int) -> None:
    _SESSIONS.pop(user_id, None)
