from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_user_agent, get_current_user
from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, create_refresh_token, decode_token, verify_password
from app.models.audit_log import AuditAction
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenPair
from app.schemas.user import UserRead
from app.services.audit import log_audit


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    identifier = (payload.email or payload.username or "").strip().lower()

    # The platform historically uses email as the primary login identifier while still
    # accepting a legacy `username` field from old frontend clients.
    user = db.execute(select(User).where(User.email == identifier)).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action=AuditAction.LOGIN_FAILED,
            entity_type="User",
            entity_id=identifier,
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
        )
        db.commit()
        raise UnauthorizedError("Invalid credentials")
    
    if not user.is_active:
        raise UnauthorizedError("User inactive")

    extra = {"org_id": str(user.organization_id), "role": user.role.value, "platform_admin": user.is_platform_admin}
    access = create_access_token(subject=str(user.id), extra=extra)
    refresh = create_refresh_token(subject=str(user.id))

    log_audit(
        db,
        action=AuditAction.LOGIN,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        entity_type="User",
        entity_id=str(user.id),
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    return TokenPair(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        claims = decode_token(payload.refresh_token)
    except ValueError as exc:
        raise UnauthorizedError(str(exc))
    if claims.get("type") != "refresh":
        raise UnauthorizedError("Wrong token type")
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    extra = {"org_id": str(user.organization_id), "role": user.role.value, "platform_admin": user.is_platform_admin}
    return TokenPair(
        access_token=create_access_token(subject=str(user.id), extra=extra),
        refresh_token=create_refresh_token(subject=str(user.id)),
    )


@router.get("/me", response_model=UserRead)
def me(current_user: User = Depends(get_current_user)):
    return current_user