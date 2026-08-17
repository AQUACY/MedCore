from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user, get_user_permissions
from app.core.security import create_access_token, create_refresh_token, safe_decode_token, verify_password
from app.models.identity import Role, User
from app.schemas.api import LoginRequest, TokenResponse
from app.services import hms_session
from app.services import knowledge_session
from app.services import ticketing_session

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": str(user.email),
        "username": user.username,
        "full_name": user.full_name,
        "staff_id": user.staff_id,
        "department_id": user.department_id,
        "roles": [{"code": r.code, "name": r.name} for r in user.roles],
        "permissions": sorted(get_user_permissions(user)),
    }


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions))
        .filter((User.username == payload.username) | (User.email == payload.username))
        .first()
    )
    if not user or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    # Connected apps authenticate the user themselves; MedCore AI only holds their tokens.
    await ticketing_session.sign_in(user.id, user.username, payload.password)
    await hms_session.sign_in(
        user.id,
        user.username,
        payload.password,
        email=str(user.email) if user.email else None,
    )
    await knowledge_session.sign_in(user.id, user.username, payload.password)
    return TokenResponse(
        access_token=create_access_token(
            str(user.id),
            extra={
                "username": user.username,
                "full_name": user.full_name,
                "staff_id": user.staff_id,
                "permissions": sorted(get_user_permissions(user)),
            },
        ),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    data = serialize_user(user)
    data["connected_apps"] = {
        "ticketing": bool(ticketing_session.token(user.id)),
        "hms": bool(hms_session.token(user.id)),
        "knowledge": bool(knowledge_session.token(user.id)),
    }
    errors: dict[str, str] = {}
    hms_error = hms_session.last_error(user.id)
    if not data["connected_apps"]["hms"] and hms_error:
        errors["hms"] = hms_error
    data["connection_errors"] = errors
    return data


@router.post("/logout")
def logout(user: User = Depends(get_current_user)):
    ticketing_session.sign_out(user.id)
    hms_session.sign_out(user.id)
    knowledge_session.sign_out(user.id)
    return {"ok": True}


@router.post("/refresh", response_model=TokenResponse)
def refresh(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)):
    if not creds:
        raise HTTPException(status_code=401, detail="Refresh token required")
    payload = safe_decode_token(creds.credentials)
    if not payload or payload.get("type") != "refresh" or not payload.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions))
        .filter(User.id == int(payload["sub"]), User.is_active.is_(True))
        .first()
    )
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return TokenResponse(
        access_token=create_access_token(
            str(user.id),
            extra={
                "username": user.username,
                "full_name": user.full_name,
                "staff_id": user.staff_id,
                "permissions": sorted(get_user_permissions(user)),
            },
        ),
        refresh_token=create_refresh_token(str(user.id)),
    )
