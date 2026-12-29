from datetime import timedelta, date as _date
from typing import Generator
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_listener import current_actor_id
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_token
from app.models.enums import Role
from app.models.impersonation import ImpersonationSession
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise UnauthorizedError("Missing bearer token")
    try:
        payload = decode_token(creds.credentials)
    except ValueError as exc:
        raise UnauthorizedError(str(exc))
    if payload.get("type") != "access":
        raise UnauthorizedError("Wrong token type")
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise UnauthorizedError("Invalid token payload")

    user = db.get(User, UUID(user_id_str))
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")

    # ---- Token version check — invalidates JWTs after password change ----
    token_tv = payload.get("tv", 0)
    if getattr(user, "token_version", 0) != token_tv:
        raise UnauthorizedError("Session expired. Please log in again.")

    # ---- Impersonation context ----
    imp_session_id = payload.get("imp_session")
    if imp_session_id:
        session = db.execute(
            select(ImpersonationSession).where(
                ImpersonationSession.id == UUID(imp_session_id),
            )
        ).scalar_one_or_none()
        if session is None or session.status != "ACCEPTED":
            raise UnauthorizedError("Impersonation session no longer valid")

        from datetime import datetime, timezone
        if session.expires_at and session.expires_at < datetime.now(timezone.utc):
            session.status = "EXPIRED"
            session.ended_at = datetime.now(timezone.utc)
            session.ended_by = "expiry"
            db.commit()
            raise UnauthorizedError("Impersonation session expired")

        if session.target_user_id != user.id:
            raise UnauthorizedError("Impersonation token mismatch")

        request.state.impersonated_by = session.platform_admin_id
        request.state.impersonation_session_id = session.id

    # Set context for the audit listener AND request handlers
    request.state.current_user = user
    current_actor_id.set(user.id)
    return user


def require_roles(*roles: Role):
    def _inner(current_user: User = Depends(get_current_user)) -> User:
        if current_user.is_platform_admin:
            return current_user
        if current_user.role not in roles:
            raise ForbiddenError(f"Requires one of: {[r.value for r in roles]}")
        return current_user
    return _inner


def require_platform_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_platform_admin:
        raise ForbiddenError("Platform admin required")
    return current_user


def get_client_ip(request: Request) -> str | None:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else None


def get_user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")


def require_operational_access(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Allow read-only access when expired/locked/cancelled; block writes with 403.

    Returns user on success, raises 403 with structured detail on write lockout
    so the frontend interceptor can recognize it.
    """
    if current_user.is_platform_admin:
        return current_user

    # Always allow read-only requests so owners can still view products, stock, and reports
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return current_user

    from app.models.enums import OrganizationStatus
    from app.models.organization import Organization
    from app.models.subscription import Subscription

    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    if org.status == OrganizationStatus.SUSPENDED:
        raise HTTPException(403, detail={
            "code": "SUBSCRIPTION_LOCKED",
            "message": "Your organization's subscription is locked (read-only mode). Please renew your subscription to continue.",
        })
    if org.status == OrganizationStatus.CANCELLED:
        raise HTTPException(403, detail={
            "code": "SUBSCRIPTION_CANCELLED",
            "message": "Your organization's subscription was cancelled (read-only mode). Please contact AJX to resolve the payment issue.",
        })

    # Use .scalars().first() because orgs can have multiple historical subscription rows
    sub = db.execute(
        select(Subscription)
        .where(
            Subscription.organization_id == current_user.organization_id,
            Subscription.status.in_(["TRIAL", "ACTIVE", "GRACE"]),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
    ).scalars().first()

    today = _date.today()

    if not sub:
        if org.trial_ends_at and org.trial_ends_at.date() >= today:
            return current_user
        raise HTTPException(403, detail={
            "code": "TRIAL_EXPIRED",
            "message": "Your free trial has expired (read-only mode). Please choose a subscription plan to continue using AJX TradePro.",
        })

    days_left = (sub.expiry_date - today).days

    if sub.is_trial or sub.status == "TRIAL":
        if days_left < 0:
            raise HTTPException(403, detail={
                "code": "TRIAL_EXPIRED",
                "message": "Your free trial has expired (read-only mode). Please choose a subscription plan to continue using AJX TradePro.",
            })
        return current_user

    if days_left < 0:
        grace_until = sub.expiry_date + timedelta(days=sub.grace_period_days)
        if today > grace_until:
            raise HTTPException(403, detail={
                "code": "SUBSCRIPTION_LOCKED",
                "message": "Your organization's subscription is locked (read-only mode). Please renew your subscription to continue.",
            })

    return current_user