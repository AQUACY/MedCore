from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import safe_decode_token
from app.models.identity import Role, User

bearer = HTTPBearer(auto_error=False)


def get_user_permissions(user: User) -> set[str]:
    perms: set[str] = set()
    for role in user.roles:
        if not role.is_active:
            continue
        for p in role.permissions:
            perms.add(p.code)
    return perms


def get_current_user(
    db: Session = Depends(get_db),
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> User:
    if not creds:
        raise HTTPException(status_code=401, detail="Authentication required")
    payload = safe_decode_token(creds.credentials)
    if not payload or payload.get("type") != "access" or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid token")
    user = (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions))
        .filter(User.id == int(payload["sub"]), User.is_active.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_permission(*codes: str):
    def _dep(user: User = Depends(get_current_user)) -> User:
        perms = get_user_permissions(user)
        if not perms.intersection(set(codes)):
            raise HTTPException(status_code=403, detail="Permission denied")
        return user

    return _dep
