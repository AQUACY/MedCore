"""Per-user Ticketing sessions.

MedCore AI does not own ticket data or ticket permissions. When a user signs in we
sign in to the Ticketing app with the same credentials and keep that app's token in
memory for the session, so Ticketing keeps enforcing its own rules for the real user.
Passwords are never stored.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.services import runtime_config

# medcore user_id -> ticketing session
_SESSIONS: dict[int, dict[str, Any]] = {}


def _base() -> str:
    return runtime_config.system_url("ticketing")


async def sign_in(user_id: int, username: str, password: str) -> bool:
    """Exchange the user's credentials for a Ticketing token. Never raises."""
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

        _SESSIONS[user_id] = {
            "access_token": token,
            "refresh_token": tokens.get("refresh_token"),
            "ticketing_user_id": profile.get("id"),
            "username": profile.get("username") or username,
            "full_name": profile.get("full_name"),
            "permissions": set(profile.get("permissions") or []),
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


def ticketing_user_id(user_id: int) -> int | None:
    session = _SESSIONS.get(user_id)
    return session.get("ticketing_user_id") if session else None


def permissions(user_id: int) -> set[str]:
    session = _SESSIONS.get(user_id)
    return set(session.get("permissions") or []) if session else set()


def sign_out(user_id: int) -> None:
    _SESSIONS.pop(user_id, None)
