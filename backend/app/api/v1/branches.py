from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_platform_admin, require_roles
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
# NEW: Import encryption helper
from app.core.mpesa_config import encrypt_secret
from app.models.branch import Branch
from app.models.enums import Role
from app.models.organization import Organization
from app.models.user import User
from app.schemas.branch import BranchCreate, BranchRead, BranchUpdate


router = APIRouter(prefix="/branches", tags=["branches"])


# ===========================================================================
# Create — super admin only (requires organization_id)
# ===========================================================================
@router.post("", response_model=BranchRead, status_code=201)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    """Create a branch for a specific tenant. Super admin only."""
    org = db.get(Organization, payload.organization_id)
    if not org:
        raise NotFoundError("Organization not found")

    exists = (
        db.query(Branch)
        .filter(
            Branch.organization_id == payload.organization_id,
            Branch.code == payload.code,
        )
        .first()
    )
    if exists:
        raise ConflictError("Branch code already exists in this organization")

    # If creating with M-Pesa settings, encrypt secrets immediately
    settings = payload.settings or {}
    if "mpesa" in settings and isinstance(settings["mpesa"], dict):
        settings["mpesa"] = _encrypt_mpesa_secrets(settings["mpesa"])

    branch = Branch(
        organization_id=payload.organization_id,
        name=payload.name,
        code=payload.code,
        is_warehouse=payload.is_warehouse,
        address=payload.address,
        phone=payload.phone,
        settings=settings,
    )
    db.add(branch)
    db.commit()
    db.refresh(branch)
    return branch


# ===========================================================================
# Read — any authenticated user sees their own org's branches
# ===========================================================================
@router.get("", response_model=list[BranchRead])
def list_branches(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return (
        db.query(Branch)
        .filter(Branch.organization_id == current_user.organization_id)
        .order_by(Branch.created_at.asc())
        .all()
    )


@router.get("/{branch_id}", response_model=BranchRead)
def get_branch(
    branch_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    branch = db.get(Branch, branch_id)
    if branch is None or branch.organization_id != current_user.organization_id:
        raise NotFoundError("Branch not found")
    return branch


# ===========================================================================
# Update — owner/manager
# ===========================================================================
@router.patch("/{branch_id}", response_model=BranchRead)
def update_branch(
    branch_id: str,
    payload: BranchUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    branch = db.get(Branch, branch_id)
    if branch is None or branch.organization_id != current_user.organization_id:
        raise NotFoundError("Branch not found")

    update = payload.model_dump(exclude_unset=True)

    if "code" in update and update["code"] and update["code"] != branch.code:
        conflict = (
            db.query(Branch)
            .filter(
                Branch.organization_id == current_user.organization_id,
                Branch.code == update["code"],
                Branch.id != branch.id,
            )
            .first()
        )
        if conflict:
            raise ConflictError("Branch code already exists in this organization")

    # Safely merge JSON settings so we don't wipe other keys
    if "settings" in update and update["settings"] is not None:
        current_settings = dict(branch.settings or {})
        
        # --- NEW: Encrypt M-Pesa credentials ---
        incoming_settings = update["settings"]
        if "mpesa" in incoming_settings and isinstance(incoming_settings["mpesa"], dict):
            incoming_settings["mpesa"] = _encrypt_mpesa_secrets(incoming_settings["mpesa"])
            
        # Shallow merge (mpesa dict is fully replaced by the new one)
        current_settings.update(incoming_settings)
        update["settings"] = current_settings

    for field, value in update.items():
        setattr(branch, field, value)

    db.commit()
    db.refresh(branch)
    return branch


# ===========================================================================
# Activate / Deactivate
# ===========================================================================
@router.post("/{branch_id}/deactivate", response_model=BranchRead)
def deactivate_branch(
    branch_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    branch = db.get(Branch, branch_id)
    if branch is None or branch.organization_id != current_user.organization_id:
        raise NotFoundError("Branch not found")

    active_count = (
        db.query(Branch)
        .filter(
            Branch.organization_id == current_user.organization_id,
            Branch.is_active.is_(True),
            Branch.id != branch.id,
        )
        .count()
    )
    if active_count == 0:
        raise HTTPException(
            status_code=400,
            detail="Cannot deactivate the last active branch in the organization",
        )

    branch.is_active = False
    db.commit()
    db.refresh(branch)
    return branch


@router.post("/{branch_id}/activate", response_model=BranchRead)
def activate_branch(
    branch_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(Role.OWNER, Role.MANAGER)),
):
    branch = db.get(Branch, branch_id)
    if branch is None or branch.organization_id != current_user.organization_id:
        raise NotFoundError("Branch not found")

    branch.is_active = True
    db.commit()
    db.refresh(branch)
    return branch


# ===========================================================================
# HELPERS
# ===========================================================================
def _encrypt_mpesa_secrets(mpesa: dict) -> dict:
    """
    Takes the incoming M-Pesa settings dict, encrypts consumer_secret and
    channel passkeys, and removes the plaintext values before storage.
    """
    updated = dict(mpesa)

    # Encrypt root-level consumer secret
    cs = updated.pop("consumer_secret", None)
    if cs and isinstance(cs, str) and cs.strip():
        updated["consumer_secret_encrypted"] = encrypt_secret(cs.strip())

    # Encrypt per-channel passkeys
    channels = updated.get("channels")
    if isinstance(channels, list):
        updated_channels = []
        for ch in channels:
            if not isinstance(ch, dict):
                continue
            ch_copy = dict(ch)
            pk = ch_copy.pop("passkey", None)
            if pk and isinstance(pk, str) and pk.strip():
                ch_copy["passkey_encrypted"] = encrypt_secret(pk.strip())
            updated_channels.append(ch_copy)
        updated["channels"] = updated_channels

    return updated