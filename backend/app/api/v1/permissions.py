from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.core.permissions import (
    PERMISSION_KEYS,
    ROLE_PERMISSIONS,
    has_permission,
)
from app.models.enums import Role
from app.models.permissions import OrganizationRolePermission, UserPermission
from app.models.user import User

router = APIRouter(prefix="/permissions", tags=["permissions"])


def _check_admin(user: User, db: Session):
    if not has_permission(user, "manage_settings", db):
        raise HTTPException(status_code=403, detail="Not enough permissions")


class PermissionOverrideInput(BaseModel):
    permission: str = Field(..., min_length=1, max_length=80)
    allowed: bool


class RolePermissionOverrideInput(PermissionOverrideInput):
    role: str = Field(..., min_length=1, max_length=40)


# -----------------------------------------------------------------------------
# Catalog
# -----------------------------------------------------------------------------
@router.get("/catalog")
def get_catalog(current_user: User = Depends(deps.get_current_user)):
    return {
        "permissions": sorted(PERMISSION_KEYS),
        "roles": sorted([r.value for r in Role]),
        "defaults": {k: sorted(v) for k, v in ROLE_PERMISSIONS.items()},
    }


# -----------------------------------------------------------------------------
# Role overrides (org-wide)
# -----------------------------------------------------------------------------
@router.get("/roles/{role}")
def get_role_overrides(
    role: str,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    _check_admin(current_user, db)
    rows = db.execute(
        select(OrganizationRolePermission).where(
            OrganizationRolePermission.organization_id == current_user.organization_id,
            OrganizationRolePermission.role == role.upper(),
        )
    ).scalars().all()
    return [{"permission": r.permission, "allowed": r.allowed} for r in rows]


@router.post("/roles/{role}")
def set_role_override(
    role: str,
    payload: PermissionOverrideInput,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    _check_admin(current_user, db)

    if payload.permission not in PERMISSION_KEYS:
        raise HTTPException(status_code=400, detail="Unknown permission")

    existing = db.execute(
        select(OrganizationRolePermission).where(
            OrganizationRolePermission.organization_id == current_user.organization_id,
            OrganizationRolePermission.role == role.upper(),
            OrganizationRolePermission.permission == payload.permission,
        )
    ).scalar_one_or_none()

    if existing:
        existing.allowed = payload.allowed
    else:
        db.add(OrganizationRolePermission(
            organization_id=current_user.organization_id,
            role=role.upper(),
            permission=payload.permission,
            allowed=payload.allowed,
        ))
    db.commit()
    return {"status": "success"}


@router.delete("/roles/{role}/{permission}")
def delete_role_override(
    role: str,
    permission: str,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """Delete the override and revert to the system default."""
    _check_admin(current_user, db)
    existing = db.execute(
        select(OrganizationRolePermission).where(
            OrganizationRolePermission.organization_id == current_user.organization_id,
            OrganizationRolePermission.role == role.upper(),
            OrganizationRolePermission.permission == permission,
        )
    ).scalar_one_or_none()
    if existing:
        db.delete(existing)
        db.commit()
    return {"status": "success"}


# -----------------------------------------------------------------------------
# User overrides (individual)
# -----------------------------------------------------------------------------
@router.get("/users/{user_id}")
def get_user_overrides(
    user_id: UUID,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    _check_admin(current_user, db)
    rows = db.execute(
        select(UserPermission).where(
            UserPermission.organization_id == current_user.organization_id,
            UserPermission.user_id == user_id,
        )
    ).scalars().all()
    return [{"permission": r.permission, "allowed": r.allowed} for r in rows]


@router.post("/users/{user_id}")
def set_user_override(
    user_id: UUID,
    payload: PermissionOverrideInput,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    _check_admin(current_user, db)

    if payload.permission not in PERMISSION_KEYS:
        raise HTTPException(status_code=400, detail="Unknown permission")

    target = db.get(User, user_id)
    if not target or target.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="User not found")
    if target.role == Role.OWNER and current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can override owner permissions")

    existing = db.execute(
        select(UserPermission).where(
            UserPermission.organization_id == current_user.organization_id,
            UserPermission.user_id == user_id,
            UserPermission.permission == payload.permission,
        )
    ).scalar_one_or_none()

    if existing:
        existing.allowed = payload.allowed
    else:
        db.add(UserPermission(
            organization_id=current_user.organization_id,
            user_id=user_id,
            permission=payload.permission,
            allowed=payload.allowed,
        ))
    db.commit()
    return {"status": "success"}


@router.delete("/users/{user_id}/{permission}")
def delete_user_override(
    user_id: UUID,
    permission: str,
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    _check_admin(current_user, db)
    existing = db.execute(
        select(UserPermission).where(
            UserPermission.organization_id == current_user.organization_id,
            UserPermission.user_id == user_id,
            UserPermission.permission == permission,
        )
    ).scalar_one_or_none()
    if existing:
        db.delete(existing)
        db.commit()
    return {"status": "success"}


# -----------------------------------------------------------------------------
# Current user's effective permissions (frontend menu control)
# -----------------------------------------------------------------------------
@router.get("/me")
def my_permissions(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    return {
        "permissions": [
            p for p in PERMISSION_KEYS
            if has_permission(current_user, p, db)
        ]
    }