from typing import Any, Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_log import AuditAction, AuditLog


def log_audit(
    db: Session,
    *,
    action: AuditAction,
    organization_id: Optional[UUID] = None,
    actor_user_id: Optional[UUID] = None,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    description: Optional[str] = None,   # <-- NEW
    reason: Optional[str] = None,
    before: Optional[dict[str, Any]] = None,
    after: Optional[dict[str, Any]] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditLog:
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,   # <-- NEW
        reason=reason,
        before=before,
        after=after,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(entry)
    return entry