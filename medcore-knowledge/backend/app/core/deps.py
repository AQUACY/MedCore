from dataclasses import dataclass, field
from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.security import safe_decode_token
from app.shared.models.user import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


@dataclass
class AccessContext:
    user_id: int
    facility_id: int | None
    department_id: int | None
    role_codes: set[str]
    permissions: set[str]
    max_classification_level: int
    department_scope: set[int]
    owned_document_ids: set[int] = field(default_factory=set)
    is_admin: bool = False

    def has(self, *codes: str) -> bool:
        return self.is_admin or any(c in self.permissions for c in codes)


def get_user_permissions(user: User) -> set[str]:
    perms: set[str] = set()
    for role in user.roles:
        for perm in role.permissions:
            perms.add(perm.code)
    return perms


def _max_classification(permissions: set[str], is_admin: bool) -> int:
    if is_admin or "document.confidential.view" in permissions:
        return 4
    if "document.restricted.view" in permissions:
        return 3
    return 2


def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = safe_decode_token(token)
    if not payload or payload.get("type") != "access":
        raise credentials_exception
    user_id = payload.get("sub")
    if not user_id:
        raise credentials_exception
    user = (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions), joinedload(User.department))
        .filter(User.id == int(user_id), User.is_active.is_(True))
        .first()
    )
    if not user:
        raise credentials_exception
    return user


def get_access_context(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AccessContext:
    from app.modules.governance.models.document import Document

    perms = get_user_permissions(user)
    role_codes = {r.code for r in user.roles}
    is_admin = "system_admin" in role_codes or "knowledge_admin" in role_codes
    owned = {
        row.id
        for row in db.query(Document.id).filter(Document.owner_user_id == user.id, Document.is_deleted.is_(False))
    }
    scope: set[int] = set()
    if user.department_id:
        scope.add(user.department_id)
    return AccessContext(
        user_id=user.id,
        facility_id=user.facility_id,
        department_id=user.department_id,
        role_codes=role_codes,
        permissions=perms,
        max_classification_level=_max_classification(perms, is_admin),
        department_scope=scope,
        owned_document_ids=owned,
        is_admin=is_admin,
    )


def require_permission(*required: str) -> Callable:
    def dependency(
        user: User = Depends(get_current_user),
        ctx: AccessContext = Depends(get_access_context),
    ) -> User:
        if not ctx.has(*required):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: one of {required}",
            )
        return user

    return dependency
