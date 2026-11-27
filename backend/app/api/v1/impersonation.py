from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, get_user_agent, require_platform_admin
from app.core.database import get_db
from app.core.security import create_access_token, create_refresh_token
from app.models.audit_log import AuditAction
from app.models.enums import Role
from app.models.impersonation import ImpersonationSession
from app.models.organization import Organization
from app.models.user import User
from app.services.audit import log_audit

router = APIRouter(prefix="/impersonation", tags=["impersonation"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class RequestImpersonationInput(BaseModel):
    target_user_id: UUID
    reason: Optional[str] = Field(None, max_length=500)
    duration_hours: Optional[int] = Field(None, ge=1, le=168)
    until_ended: bool = False


class ImpersonationSessionResponse(BaseModel):
    id: UUID
    platform_admin_id: UUID
    platform_admin_name: Optional[str] = None
    target_user_id: UUID
    target_user_name: Optional[str] = None
    organization_id: UUID
    organization_name: Optional[str] = None
    status: str
    duration_hours: Optional[int]
    until_ended: bool
    reason: Optional[str]
    requested_at: datetime
    accepted_at: Optional[datetime]
    expires_at: Optional[datetime]
    ended_at: Optional[datetime]

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _to_response(db: Session, s: ImpersonationSession) -> ImpersonationSessionResponse:
    admin = db.get(User, s.platform_admin_id)
    target = db.get(User, s.target_user_id)
    org = db.get(Organization, s.organization_id)
    return ImpersonationSessionResponse(
        id=s.id,
        platform_admin_id=s.platform_admin_id,
        platform_admin_name=admin.full_name if admin else None,
        target_user_id=s.target_user_id,
        target_user_name=target.full_name if target else None,
        organization_id=s.organization_id,
        organization_name=org.name if org else None,
        status=s.status,
        duration_hours=s.duration_hours,
        until_ended=s.until_ended,
        reason=s.reason,
        requested_at=s.requested_at,
        accepted_at=s.accepted_at,
        expires_at=s.expires_at,
        ended_at=s.ended_at,
    )


# ---------------------------------------------------------------------------
# Admin: request impersonation
# ---------------------------------------------------------------------------
@router.post("/request", response_model=ImpersonationSessionResponse)
def request_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_platform_admin),
    payload: RequestImpersonationInput,
    request: Request,
):
    if not payload.until_ended and not payload.duration_hours:
        raise HTTPException(status_code=400, detail="Provide duration_hours or set until_ended")

    target = db.get(User, payload.target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found")
    if target.role != Role.OWNER:
        raise HTTPException(status_code=400, detail="Can only impersonate the Owner of an organization")

    existing = db.execute(
        select(ImpersonationSession).where(
            ImpersonationSession.organization_id == target.organization_id,
            ImpersonationSession.status.in_(["PENDING", "ACCEPTED"]),
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=400,
            detail=f"An impersonation request is already {existing.status} for this organization",
        )

    session = ImpersonationSession(
        organization_id=target.organization_id,
        platform_admin_id=current_user.id,
        target_user_id=target.id,
        status="PENDING",
        duration_hours=payload.duration_hours,
        until_ended=payload.until_ended,
        reason=payload.reason,
        requested_at=datetime.now(timezone.utc),
    )
    db.add(session)
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=session.organization_id,
        actor_user_id=current_user.id,
        entity_type="ImpersonationSession",
        entity_id=str(session.id),
        description=f"Impersonation requested by {current_user.full_name} for {payload.duration_hours or 'until-ended'}",
        after={"duration_hours": payload.duration_hours, "until_ended": payload.until_ended},
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    db.refresh(session)
    return _to_response(db, session)


# ---------------------------------------------------------------------------
# Owner: see pending requests
# ---------------------------------------------------------------------------
@router.get("/pending", response_model=List[ImpersonationSessionResponse])
def list_pending(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can view pending impersonation requests")

    rows = db.execute(
        select(ImpersonationSession).where(
            ImpersonationSession.organization_id == current_user.organization_id,
            ImpersonationSession.status == "PENDING",
        ).order_by(ImpersonationSession.requested_at.desc())
    ).scalars().all()
    return [_to_response(db, r) for r in rows]


# ---------------------------------------------------------------------------
# Owner: accept / decline / revoke
# ---------------------------------------------------------------------------
@router.post("/{session_id}/accept", response_model=ImpersonationSessionResponse)
def accept_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    session_id: UUID,
    request: Request,
):
    session = db.get(ImpersonationSession, session_id)
    if not session or session.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can accept")
    if session.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")

    now = datetime.now(timezone.utc)
    session.status = "ACCEPTED"
    session.accepted_at = now
    if not session.until_ended:
        session.expires_at = now + timedelta(hours=session.duration_hours or 1)

    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=session.organization_id,
        actor_user_id=current_user.id,
        entity_type="ImpersonationSession",
        entity_id=str(session.id),
        description=f"Impersonation accepted by owner {current_user.full_name}",
        after={"status": "ACCEPTED", "expires_at": session.expires_at.isoformat() if session.expires_at else None},
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    db.commit()
    db.refresh(session)
    return _to_response(db, session)


@router.post("/{session_id}/decline", response_model=ImpersonationSessionResponse)
def decline_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    session_id: UUID,
    reason: Optional[str] = None,
):
    session = db.get(ImpersonationSession, session_id)
    if not session or session.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can decline")
    if session.status != "PENDING":
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")

    session.status = "DECLINED"
    session.declined_at = datetime.now(timezone.utc)
    session.decline_reason = reason
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=session.organization_id,
        actor_user_id=current_user.id,
        entity_type="ImpersonationSession",
        entity_id=str(session.id),
        description=f"Impersonation declined — reason: {reason or 'none'}",
    )
    db.commit()
    db.refresh(session)
    return _to_response(db, session)


@router.post("/{session_id}/revoke", response_model=ImpersonationSessionResponse)
def revoke_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    session_id: UUID,
):
    session = db.get(ImpersonationSession, session_id)
    if not session or session.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owners can revoke")
    if session.status not in ("PENDING", "ACCEPTED"):
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")

    session.status = "ENDED"
    session.ended_at = datetime.now(timezone.utc)
    session.ended_by = "owner"
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=session.organization_id,
        actor_user_id=current_user.id,
        entity_type="ImpersonationSession",
        entity_id=str(session.id),
        description=f"Impersonation revoked by owner {current_user.full_name}",
    )
    db.commit()
    db.refresh(session)
    return _to_response(db, session)


# ---------------------------------------------------------------------------
# Admin: get active / enter / exit / resume
# ---------------------------------------------------------------------------
@router.get("/active", response_model=Optional[ImpersonationSessionResponse])
def get_active(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_platform_admin),
):
    session = db.execute(
        select(ImpersonationSession).where(
            ImpersonationSession.platform_admin_id == current_user.id,
            ImpersonationSession.status == "ACCEPTED",
        ).order_by(ImpersonationSession.accepted_at.desc())
    ).scalar_one_or_none()
    if not session:
        return None

    if session.expires_at and session.expires_at < datetime.now(timezone.utc):
        session.status = "EXPIRED"
        session.ended_at = datetime.now(timezone.utc)
        session.ended_by = "expiry"
        db.commit()
        return None

    return _to_response(db, session)


@router.post("/{session_id}/enter")
def enter_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_platform_admin),
    session_id: UUID,
):
    session = db.get(ImpersonationSession, session_id)
    if not session or session.platform_admin_id != current_user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "ACCEPTED":
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")
    if session.expires_at and session.expires_at < datetime.now(timezone.utc):
        session.status = "EXPIRED"
        session.ended_by = "expiry"
        session.ended_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(status_code=400, detail="Session expired")

    target = db.get(User, session.target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Target user no longer exists")

    # CRITICAL FIX: include "tv" (token_version) and "branch_id" so /auth/me
    # and get_current_user accept this token.
    extra = {
        "org_id": str(target.organization_id),
        "role": target.role.value,
        "platform_admin": target.is_platform_admin,
        "branch_id": str(target.branch_id) if target.branch_id else None,
        "tv": target.token_version or 0,
        "imp_session": str(session.id),
        "imp": str(current_user.id),
    }
    token = create_access_token(subject=str(target.id), extra=extra)
    return {"access_token": token, "expires_at": session.expires_at}


@router.post("/{session_id}/exit", response_model=ImpersonationSessionResponse)
def exit_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_platform_admin),
    session_id: UUID,
):
    session = db.get(ImpersonationSession, session_id)
    if not session or session.platform_admin_id != current_user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "ACCEPTED":
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")

    session.status = "ENDED"
    session.ended_at = datetime.now(timezone.utc)
    session.ended_by = "admin"
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=session.organization_id,
        actor_user_id=current_user.id,
        entity_type="ImpersonationSession",
        entity_id=str(session.id),
        description=f"Impersonation session ended by {current_user.full_name}",
    )
    db.commit()
    db.refresh(session)
    return _to_response(db, session)


@router.post("/{session_id}/resume")
def resume_impersonation(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_platform_admin),
    session_id: UUID,
):
    """
    Resume from impersonation — ends the session and issues a fresh admin access token.
    Called by the admin using their ORIGINAL admin token (not the impersonation token).
    """
    session = db.get(ImpersonationSession, session_id)
    if not session or session.platform_admin_id != current_user.id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status not in ("ACCEPTED", "EXPIRED"):
        raise HTTPException(status_code=400, detail=f"Session is {session.status}")

    if session.status == "ACCEPTED":
        session.status = "ENDED"
        session.ended_at = datetime.now(timezone.utc)
        session.ended_by = "admin"
        log_audit(
            db,
            action=AuditAction.UPDATE,
            organization_id=session.organization_id,
            actor_user_id=current_user.id,
            entity_type="ImpersonationSession",
            entity_id=str(session.id),
            description=f"Impersonation session ended by {current_user.full_name}",
        )
        db.commit()

    extra = {
        "org_id": str(current_user.organization_id) if current_user.organization_id else None,
        "role": current_user.role.value,
        "platform_admin": current_user.is_platform_admin,
        "branch_id": str(current_user.branch_id) if current_user.branch_id else None,
        "tv": current_user.token_version,
    }
    access = create_access_token(subject=str(current_user.id), extra=extra)
    refresh = create_refresh_token(
        subject=str(current_user.id),
        extra={"tv": current_user.token_version},
    )
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
    }


@router.get("/history", response_model=List[ImpersonationSessionResponse])
def get_history(
    *,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = 50,
):
    """Owner sees sessions against their org. Admin sees sessions they initiated."""
    if current_user.is_platform_admin:
        stmt = select(ImpersonationSession).where(
            ImpersonationSession.platform_admin_id == current_user.id,
        )
    else:
        stmt = select(ImpersonationSession).where(
            ImpersonationSession.organization_id == current_user.organization_id,
        )
    rows = db.execute(
        stmt.order_by(ImpersonationSession.requested_at.desc()).limit(limit)
    ).scalars().all()
    return [_to_response(db, r) for r in rows]