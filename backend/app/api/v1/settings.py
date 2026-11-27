from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.audit_log import AuditAction
from app.models.enums import Role
from app.models.organization import Organization
from app.models.user import User
from app.schemas.settings import (
    OrganizationInfo,
    OrganizationSettings,
    OrganizationSettingsUpdate,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=OrganizationInfo)
def get_settings(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> OrganizationInfo:
    """Return current org info and settings."""
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    return OrganizationInfo(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        business_type=org.business_type.value if hasattr(org.business_type, "value") else str(org.business_type),
        settings=OrganizationSettings(**(org.settings or {})),
    )


@router.patch("", response_model=OrganizationInfo)
def update_settings(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: OrganizationSettingsUpdate,
) -> OrganizationInfo:
    """Update org settings. Only OWNER can do this."""
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only the owner can update settings")
    
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    
    # Merge new settings into existing
    current_settings = dict(org.settings or {})
    update_data = payload.model_dump(exclude_unset=True, mode="json")
    current_settings.update(update_data)
    
    org.settings = current_settings

    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="OrganizationSettings",
        entity_id=str(current_user.organization_id),
        description=f"Organization settings updated by {current_user.full_name}",
    )

    db.commit()
    db.refresh(org)
    
    return OrganizationInfo(
        id=str(org.id),
        name=org.name,
        slug=org.slug,
        business_type=org.business_type.value if hasattr(org.business_type, "value") else str(org.business_type),
        settings=OrganizationSettings(**(org.settings or {})),
    )