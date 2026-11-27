"""Organization-scoped audit log for owners and managers.

Retention: 30 days. Older records are hidden from the tenant view.
Platform admins can still see the full history via /platform/audit.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.core.permissions import require_permission
from app.models.audit_log import AuditLog
from app.models.user import User

router = APIRouter(prefix="/audit", tags=["audit"])

RETENTION_DAYS = 30


def _org_audit_filters(
    org_id,
    start_date: Optional[str],
    end_date: Optional[str],
    action: Optional[str],
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    filters = [
        AuditLog.organization_id == org_id,
        AuditLog.created_at >= cutoff,  # 30-day retention
    ]
    if action:
        filters.append(AuditLog.action == action)
    if start_date:
        try:
            sd = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            filters.append(AuditLog.created_at >= sd)
        except ValueError:
            pass
    if end_date:
        try:
            ed = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            ed = ed.replace(hour=23, minute=59, second=59)
            filters.append(AuditLog.created_at <= ed)
        except ValueError:
            pass
    return filters


@router.get("")
def list_org_audit(
    action: Optional[str] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("view_audit_logs")),
):
    filters = _org_audit_filters(
        current_user.organization_id, start_date, end_date, action
    )

    total = db.scalar(
        select(func.count()).select_from(AuditLog).where(*filters)
    ) or 0

    rows = db.execute(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()

    user_cache = {}
    out = []
    for r in rows:
        actor_name = None
        if r.actor_user_id:
            if r.actor_user_id not in user_cache:
                u = db.get(User, r.actor_user_id)
                user_cache[r.actor_user_id] = u.full_name if u else None
            actor_name = user_cache[r.actor_user_id]

        out.append({
            "id": str(r.id),
            "action": r.action.value if hasattr(r.action, "value") else str(r.action),
            "actor_name": actor_name,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "description": getattr(r, "description", None),
            "created_at": r.created_at.isoformat(),
        })

    return {
        "total": total,
        "retention_days": RETENTION_DAYS,
        "rows": out,
    }


@router.get("/actions")
def list_org_audit_actions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("view_audit_logs")),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    rows = db.execute(
        select(AuditLog.action).where(
            AuditLog.organization_id == current_user.organization_id,
            AuditLog.created_at >= cutoff,
        ).distinct()
    ).scalars().all()
    return sorted([a.value if hasattr(a, "value") else str(a) for a in rows])