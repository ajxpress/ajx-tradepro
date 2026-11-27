from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_user_agent, get_current_user
from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RefreshRequest, TokenPair
from app.schemas.user import UserRead
from app.services.audit import log_audit


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    identifier = (payload.email or payload.username or "").strip().lower()

    user = db.execute(select(User).where(User.email == identifier)).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit(
            db,
            action=AuditAction.LOGIN_FAILED,
            entity_type="User",
            entity_id=identifier,
            description=f"Failed login attempt for {identifier}",
            ip_address=get_client_ip(request),
            user_agent=get_user_agent(request),
        )
        db.commit()
        raise UnauthorizedError("Invalid credentials")

    if not user.is_active:
        raise UnauthorizedError("User inactive")

    extra = {
        "org_id": str(user.organization_id),
        "role": user.role.value,
        "platform_admin": user.is_platform_admin,
        "branch_id": str(user.branch_id) if user.branch_id else None,
        "tv": user.token_version,
    }
    access = create_access_token(subject=str(user.id), extra=extra)
    refresh = create_refresh_token(subject=str(user.id), extra={"tv": user.token_version})

    log_audit(
        db,
        action=AuditAction.LOGIN,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        entity_type="User",
        entity_id=str(user.id),
        description=f"User {user.full_name} logged in",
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

    token_tv = claims.get("tv", 0)
    if getattr(user, "token_version", 0) != token_tv:
        raise UnauthorizedError("Session expired. Please log in again.")

    extra = {
        "org_id": str(user.organization_id),
        "role": user.role.value,
        "platform_admin": user.is_platform_admin,
        "branch_id": str(user.branch_id) if user.branch_id else None,
        "tv": user.token_version,
    }
    return TokenPair(
        access_token=create_access_token(subject=str(user.id), extra=extra),
        refresh_token=create_refresh_token(subject=str(user.id), extra={"tv": user.token_version}),
    )


@router.get("/me")
def me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user_data = UserRead.model_validate(current_user).model_dump(mode="json")

    # --- Attach org-level feature flags for the frontend ---
    from app.models.organization import Organization
    org = db.get(Organization, current_user.organization_id)
    if org:
        user_data["barcode_mode"] = bool((org.settings or {}).get("barcode_mode", False))
        user_data["business_type"] = (
            org.business_type.value
            if hasattr(org.business_type, "value")
            else str(org.business_type)
        )
    else:
        user_data["barcode_mode"] = False
        user_data["business_type"] = "GENERAL_RETAIL"

    imp_by = getattr(request.state, "impersonated_by", None)
    if imp_by:
        from app.models.impersonation import ImpersonationSession
        imp_admin = db.get(User, imp_by)
        session_id = getattr(request.state, "impersonation_session_id", None)
        session = db.get(ImpersonationSession, session_id) if session_id else None
        user_data["impersonation"] = {
            "admin_name": imp_admin.full_name if imp_admin else "Unknown",
            "session_id": str(session_id) if session_id else None,
            "expires_at": session.expires_at.isoformat() if session and session.expires_at else None,
            "until_ended": session.until_ended if session else False,
        }
    else:
        user_data["impersonation"] = None

    return user_data


@router.post("/change-password")
def force_change_password(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    payload: ChangePasswordRequest,
):
    if not current_user.requires_password_change:
        raise HTTPException(
            status_code=400,
            detail="Password change not required. Use /users/me/change-password from settings.",
        )

    if len(payload.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.requires_password_change = False
    current_user.token_version = (current_user.token_version or 0) + 1
    db.commit()
    return {
        "status": "success",
        "message": "Password updated successfully. Please log in again.",
    }


# ===========================================================================
# Branch switching (OWNER only, but supports impersonation)
# ===========================================================================
class SwitchBranchResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    user: dict


@router.post("/switch-branch/{branch_id}", response_model=SwitchBranchResponse)
def switch_branch(
    *,
    branch_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Branch switcher (OWNER only).

    Behaviour differs based on context:
    - NORMAL owner: updates branch, bumps token_version, issues new access+refresh tokens.
    - DURING IMPERSONATION: updates branch but does NOT bump token_version,
      because that would invalidate the impersonated session mid-flow.
    """
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only the owner can switch branches")

    branch = db.get(Branch, branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found in your organization")
    if not branch.is_active:
        raise HTTPException(status_code=400, detail="Cannot switch to an inactive branch")
    if current_user.branch_id == branch_id:
        raise HTTPException(status_code=400, detail="Already in this branch")

    is_impersonation = bool(getattr(request.state, "impersonation_session_id", None))

    old_branch_id = current_user.branch_id
    current_user.branch_id = branch_id

    # Only bump token_version for real owner logins, not impersonated sessions
    if not is_impersonation:
        current_user.token_version = (current_user.token_version or 0) + 1

    log_audit(
        db,
        action=AuditAction.BRANCH_SWITCHED,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="User",
        entity_id=str(current_user.id),
        description=f"Owner switched from branch {old_branch_id} to {branch.name}",
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )

    db.commit()
    db.refresh(current_user)

    # Build new token
    extra = {
        "org_id": str(current_user.organization_id),
        "role": current_user.role.value,
        "platform_admin": current_user.is_platform_admin,
        "branch_id": str(current_user.branch_id),
        "tv": current_user.token_version,
    }

    # If impersonating, preserve the impersonation claims in the new token
    if is_impersonation:
        imp_session_id = getattr(request.state, "impersonation_session_id", None)
        imp_by = getattr(request.state, "impersonated_by", None)
        if imp_session_id:
            extra["imp_session"] = str(imp_session_id)
        if imp_by:
            extra["imp"] = str(imp_by)

    access = create_access_token(subject=str(current_user.id), extra=extra)
    refresh = None
    if not is_impersonation:
        refresh = create_refresh_token(
            subject=str(current_user.id),
            extra={"tv": current_user.token_version},
        )

    return SwitchBranchResponse(
        access_token=access,
        refresh_token=refresh,
        token_type="bearer",
        user={
            "id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
            "role": current_user.role.value,
            "organization_id": str(current_user.organization_id),
            "branch_id": str(current_user.branch_id),
            "is_platform_admin": current_user.is_platform_admin,
        },
    )