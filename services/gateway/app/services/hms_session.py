"""Per-user HMS sessions.

Same pattern as Ticketing: on MedCore sign-in we sign in to HMS with the same
credentials and keep that app's token in memory. HMS keeps enforcing its own rules.
Passwords are never stored.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.services import runtime_config

log = logging.getLogger(__name__)

# medcore user_id -> hms session
_SESSIONS: dict[int, dict[str, Any]] = {}
# medcore user_id -> last connect error (cleared on success)
_ERRORS: dict[int, str] = {}


def _base() -> str:
    return runtime_config.system_url("hms")


def _detail(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except Exception:
        data = {}
    detail = data.get("detail") if isinstance(data, dict) else None
    if isinstance(detail, list):
        detail = "; ".join(str(d.get("msg", d)) for d in detail)
    if isinstance(detail, dict):
        detail = detail.get("msg") or str(detail)
    return str(detail or f"HTTP {resp.status_code}")


async def sign_in(
    user_id: int,
    username: str,
    password: str,
    *,
    email: str | None = None,
) -> bool:
    """Exchange the user's credentials for an HMS token. Never raises."""
    base = _base()
    if not base:
        _ERRORS[user_id] = "HMS URL is not configured on the Systems screen."
        log.warning("HMS sign-in skipped: no base URL")
        return False

    identities: list[str] = []
    for ident in (username, email):
        value = (ident or "").strip()
        if value and value not in identities:
            identities.append(value)
    if not identities:
        _ERRORS[user_id] = "No username available to sign in to HMS."
        return False

    last_error = "HMS login failed."
    try:
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            for ident in identities:
                r = await client.post(
                    f"{base}/api/auth/login",
                    data={
                        "username": ident,
                        "password": password,
                        "grant_type": "password",
                    },
                )
                if r.status_code != 200:
                    last_error = _detail(r)
                    log.info("HMS login as %s failed: %s", ident, last_error)
                    continue
                tokens = r.json() or {}
                token = tokens.get("access_token")
                if not token:
                    last_error = "HMS login succeeded but no access_token was returned."
                    continue

                me = await client.get(
                    f"{base}/api/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                profile = me.json() if me.status_code == 200 else {}

                roles = [profile.get("role")] if profile.get("role") else []
                roles.extend(profile.get("additional_roles") or [])
                _SESSIONS[user_id] = {
                    "access_token": token,
                    "hms_user_id": profile.get("id"),
                    "username": profile.get("username") or ident,
                    "full_name": profile.get("full_name"),
                    "role": profile.get("role"),
                    "roles": [r for r in roles if r],
                    "created_at": time.time(),
                }
                _ERRORS.pop(user_id, None)
                log.info("HMS connected for MedCore user %s as %s", user_id, ident)
                return True
    except Exception as exc:
        last_error = f"HMS is unreachable ({exc.__class__.__name__})."
        log.warning("HMS sign-in error: %s", exc)

    _SESSIONS.pop(user_id, None)
    _ERRORS[user_id] = last_error
    return False


def get(user_id: int) -> dict[str, Any] | None:
    return _SESSIONS.get(user_id)


def token(user_id: int) -> str | None:
    session = _SESSIONS.get(user_id)
    return session.get("access_token") if session else None


def last_error(user_id: int) -> str | None:
    return _ERRORS.get(user_id)


def sign_out(user_id: int) -> None:
    _SESSIONS.pop(user_id, None)
    _ERRORS.pop(user_id, None)
