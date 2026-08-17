from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.database import get_db
from app.core.deps import get_current_user, get_user_permissions, require_permission
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    safe_decode_token,
    verify_password,
)
from app.shared.models.user import Role, User
from app.shared.schemas.user import (
    LoginRequest,
    MeOut,
    ProfileUpdate,
    RefreshRequest,
    TokenResponse,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.shared.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"])


def _find_user(db: Session, identifier: str) -> User | None:
    return (
        db.query(User)
        .options(
            joinedload(User.roles).joinedload(Role.permissions),
            joinedload(User.department),
            joinedload(User.facility),
        )
        .filter(or_(User.username == identifier, User.email == identifier))
        .first()
    )


def _tokens_for(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(str(user.id)),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _find_user(db, form_data.username)
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    write_audit(db, actor_user_id=user.id, action="auth.login", entity_type="user", entity_id=str(user.id))
    db.commit()
    return _tokens_for(user)


@router.post("/login/json", response_model=TokenResponse)
def login_json(payload: LoginRequest, db: Session = Depends(get_db)):
    user = _find_user(db, payload.username)
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Inactive user")
    write_audit(db, actor_user_id=user.id, action="auth.login", entity_type="user", entity_id=str(user.id))
    db.commit()
    return _tokens_for(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    data = safe_decode_token(payload.refresh_token)
    if not data or data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.query(User).filter(User.id == int(data["sub"]), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return _tokens_for(user)


def _me_out(user: User) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        phone=user.phone,
        department_id=user.department_id,
        facility_id=user.facility_id,
        is_active=user.is_active,
        auth_provider=user.auth_provider,
        roles=user.roles,
        permissions=sorted(get_user_permissions(user)),
        created_at=user.created_at,
        department=user.department,
        facility=user.facility,
    )


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return _me_out(user)


@router.patch("/me", response_model=MeOut)
def update_me(
    payload: ProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.full_name:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.new_password:
        if not payload.current_password or not verify_password(payload.current_password, user.hashed_password):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        user.hashed_password = hash_password(payload.new_password)
    write_audit(db, actor_user_id=user.id, action="profile.update", entity_type="user", entity_id=str(user.id))
    db.commit()
    fresh = _find_user(db, user.username)
    return _me_out(fresh or user)


users_router = APIRouter(prefix="/users", tags=["users"])


@users_router.get("/roles")
def list_roles(db: Session = Depends(get_db), _: User = Depends(require_permission("user.manage"))):
    return [{"id": r.id, "code": r.code, "name": r.name} for r in db.query(Role).order_by(Role.name).all()]


@users_router.get("", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_permission("user.manage", "acknowledgement.assign")),
):
    return db.query(User).options(joinedload(User.roles)).order_by(User.full_name).all()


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
        facility_id=payload.facility_id,
        hashed_password=hash_password(payload.password),
        is_active=payload.is_active,
        roles=roles,
    )
    db.add(user)
    db.flush()
    write_audit(db, actor_user_id=current.id, action="user.created", entity_type="user", entity_id=str(user.id))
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
    roles = data.pop("role_codes", None)
    password = data.pop("password", None)
    for key, value in data.items():
        setattr(user, key, value)
    if roles is not None:
        user.roles = db.query(Role).filter(Role.code.in_(roles)).all()
    if password:
        user.hashed_password = hash_password(password)
    write_audit(db, actor_user_id=current.id, action="user.update", entity_type="user", entity_id=str(user.id))
    db.commit()
    return db.query(User).options(joinedload(User.roles)).filter(User.id == user.id).first()
