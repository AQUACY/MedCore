from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import safe_decode_token

bearer = HTTPBearer(auto_error=False)


class AuthContext:
    def __init__(self, user_id: int, username: str, full_name: str, permissions: set[str], token: str):
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.permissions = permissions
        self.token = token

    def has(self, *codes: str) -> bool:
        return bool(self.permissions.intersection(set(codes)))


def get_auth(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AuthContext:
    _ = db
    if not creds:
        raise HTTPException(status_code=401, detail="Authentication required")
    payload = safe_decode_token(creds.credentials)
    if not payload or payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid token")
    perms = set(payload.get("permissions") or [])
    return AuthContext(
        user_id=int(payload["sub"]),
        username=str(payload.get("username") or ""),
        full_name=str(payload.get("full_name") or payload.get("username") or "User"),
        permissions=perms,
        token=creds.credentials,
    )


def require_perm(*codes: str):
    def _dep(auth: AuthContext = Depends(get_auth)) -> AuthContext:
        if not auth.has(*codes):
            raise HTTPException(status_code=403, detail="Permission denied by Ticketing System")
        return auth

    return _dep
