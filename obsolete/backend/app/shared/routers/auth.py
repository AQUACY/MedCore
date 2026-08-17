from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import CurrentUser, get_user_permissions, require_permission
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    safe_decode_token,
    verify_password,
)
from app.shared.models import Role, User
from app.shared.schemas.user import LoginRequest, MeOut, RefreshRequest, TokenResponse, UserCreate, UserOut, UserUpdate
from app.shared.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _find_user(db: Session, identifier: str) -> User | None:
    return (
        db.query(User)
        .options(joinedload(User.roles).joinedload(Role.permissions))
        .filter(or_(User.username == identifier, User.email == identifier))
        .first()
    )


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _find_user(db, form_data.username)
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    write_audit(db, user_id=user.id, action="auth.login", entity_type="user", entity_id=str(user.id))
    db.commit()
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/login/json", response_model=TokenResponse)
def login_json(payload: LoginRequest, db: Session = Depends(get_db)):
    user = _find_user(db, payload.username)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    write_audit(db, user_id=user.id, action="auth.login", entity_type="user", entity_id=str(user.id))
    db.commit()
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    data = safe_decode_token(payload.refresh_token)
    if not data or data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.query(User).filter(User.id == int(data["sub"]), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser):
    return MeOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        phone=user.phone,
        department_id=user.department_id,
        is_active=user.is_active,
        auth_provider=user.auth_provider,
        roles=user.roles,
        permissions=sorted(get_user_permissions(user)),
        created_at=user.created_at,
    )


users_router = APIRouter(prefix="/users", tags=["users"])


@users_router.get("", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("user.manage", "ticket.assign", "report.view")),
):
    return (
        db.query(User)
        .options(joinedload(User.roles))
        .order_by(User.full_name)
        .all()
    )


@users_router.post("", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("user.manage")),
):
    if db.query(User).filter((User.email == payload.email) | (User.username == payload.username)).first():
        raise HTTPException(status_code=400, detail="Email or username already exists")
    roles = db.query(Role).filter(Role.code.in_(payload.role_codes)).all()
    user = User(
        email=payload.email,
        username=payload.username,
        full_name=payload.full_name,
        phone=payload.phone,
        department_id=payload.department_id,
        hashed_password=hash_password(payload.password),
        is_active=payload.is_active,
        roles=roles,
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        user_id=current.id,
        action="user.created",
        entity_type="user",
        entity_id=str(user.id),
        details=payload.email,
    )
    db.commit()
    return db.query(User).options(joinedload(User.roles)).filter(User.id == user.id).first()


@users_router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_permission("user.manage")),
):
    user = db.query(User).options(joinedload(User.roles)).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    data = payload.model_dump(exclude_unset=True)
    role_codes = data.pop("role_codes", None)
    password = data.pop("password", None)
    for k, v in data.items():
        setattr(user, k, v)
    if password:
        user.hashed_password = hash_password(password)
    if role_codes is not None:
        user.roles = db.query(Role).filter(Role.code.in_(role_codes)).all()
    write_audit(
        db,
        user_id=current.id,
        action="user.updated",
        entity_type="user",
        entity_id=str(user.id),
    )
    db.commit()
    return db.query(User).options(joinedload(User.roles)).filter(User.id == user_id).first()
