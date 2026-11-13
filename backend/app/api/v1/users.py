from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_agent, require_roles
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.security import hash_password
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.enums import Role
from app.models.user import User
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.services.audit import log_audit

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead, status_code=201)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    normalized_username = payload.username.strip().lower()

    exists = (
        db.query(User)
        .filter(User.organization_id == current_user.organization_id, User.email == normalized_username)
        .first()
    )
    if exists:
        raise ConflictError("Username already in use in this organization")

    if payload.branch_id is not None:
        branch = db.get(Branch, payload.branch_id)
        if branch is None or branch.organization_id != current_user.organization_id:
            raise NotFoundError("Branch not found in this organization")

    user = User(
        organization_id=current_user.organization_id,
        email=normalized_username,  # Saves username to the email column
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
        branch_id=payload.branch_id,
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="User",
        entity_id=str(user.id),
        after={"username": normalized_username, "role": payload.role.value, "branch_id": str(payload.branch_id) if payload.branch_id else None},
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    db.refresh(user)
    return user


@router.get("", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER, Role.ACCOUNTANT)),
):
    return (
        db.query(User)
        .filter(User.organization_id == current_user.organization_id)
        .order_by(User.created_at.asc())
        .all()
    )


@router.patch("/{user_id}", response_model=UserRead)
def update_user(
    user_id: UUID,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    """Update a staff user's info or role."""
    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")

    # Prevent non-owners from promoting someone to OWNER
    if payload.role == Role.OWNER and current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can promote to OWNER")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(user, field, value)

    db.commit()
    db.refresh(user)
    return user


@router.delete("/{user_id}", status_code=204)
def deactivate_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER)),
):
    """
    Soft-delete a staff user (set is_active=False).
    Only owners can deactivate users.
    """
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")

    user = db.get(User, user_id)
    if not user or user.organization_id != current_user.organization_id:
        raise NotFoundError("User not found in this organization")

    user.is_active = False
    db.commit()
    return None