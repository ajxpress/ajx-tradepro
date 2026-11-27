"""Platform-level admin endpoints (super-admin only).

Every endpoint here requires is_platform_admin=True.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_platform_admin
from app.core.database import get_db
from app.models.branch import Branch
from app.models.enums import OrganizationStatus, Role
from app.models.organization import Organization
from app.models.subscription import SubscriptionPayment
from app.models.user import User


router = APIRouter(prefix="/platform", tags=["platform"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class PlatformStats(BaseModel):
    total_orgs: int
    total_branches: int
    total_users: int
    active_subs: int
    expiring_soon: int
    locked_orgs: int
    pending_reviews: int
    mrr_kes: Decimal


class OrgSummary(BaseModel):
    id: UUID
    name: str
    slug: str
    business_type: str
    status: str
    plan: str
    branch_count: int
    user_count: int
    created_at: datetime


class OrgDetail(OrgSummary):
    phone: Optional[str]
    email: Optional[str]
    tax_pin: Optional[str]
    trial_ends_at: Optional[datetime]
    grace_period_ends_at: Optional[datetime]
    owner_name: Optional[str]
    owner_email: Optional[str]
    branches: List[dict]
    users: List[dict]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _plan_for(org: Organization) -> str:
    settings = org.settings or {}
    return settings.get("plan", "FREE")


# ---------------------------------------------------------------------------
# Platform Stats
# ---------------------------------------------------------------------------
@router.get("/stats", response_model=PlatformStats)
def platform_stats(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
) -> PlatformStats:
    total_orgs = db.scalar(select(func.count(Organization.id))) or 0
    total_branches = db.scalar(select(func.count(Branch.id))) or 0
    total_users = db.scalar(select(func.count(User.id))) or 0

    active_subs = db.scalar(
        select(func.count(Organization.id)).where(
            Organization.status.in_([OrganizationStatus.ACTIVE, OrganizationStatus.TRIAL])
        )
    ) or 0

    now = datetime.now(timezone.utc)
    week_ahead = now + timedelta(days=7)

    expiring_soon = db.scalar(
        select(func.count(Organization.id)).where(
            Organization.trial_ends_at.isnot(None),
            Organization.trial_ends_at >= now,
            Organization.trial_ends_at <= week_ahead,
        )
    ) or 0

    locked_orgs = db.scalar(
        select(func.count(Organization.id)).where(
            Organization.status == OrganizationStatus.SUSPENDED
        )
    ) or 0

    pending_reviews = db.scalar(
        select(func.count(SubscriptionPayment.id)).where(
            SubscriptionPayment.status == "PENDING_REVIEW"
        )
    ) or 0

    thirty_days_ago = now - timedelta(days=30)
    paid_total = db.scalar(
        select(func.coalesce(func.sum(SubscriptionPayment.amount_submitted), 0)).where(
            SubscriptionPayment.status == "RECEIVED",
            SubscriptionPayment.reviewed_at >= thirty_days_ago,
        )
    ) or Decimal("0")
    mrr = Decimal(str(paid_total))

    return PlatformStats(
        total_orgs=total_orgs,
        total_branches=total_branches,
        total_users=total_users,
        active_subs=active_subs,
        expiring_soon=expiring_soon,
        locked_orgs=locked_orgs,
        pending_reviews=pending_reviews,
        mrr_kes=mrr,
    )


# ---------------------------------------------------------------------------
# Organizations — list, detail
# ---------------------------------------------------------------------------
@router.get("/organizations", response_model=List[OrgSummary])
def list_organizations(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
) -> List[OrgSummary]:
    stmt = select(Organization)

    if search:
        stmt = stmt.where(
            (Organization.name.ilike(f"%{search}%"))
            | (Organization.slug.ilike(f"%{search}%"))
        )
    if status:
        stmt = stmt.where(Organization.status == status)

    stmt = stmt.order_by(Organization.created_at.desc()).limit(limit)
    orgs = db.execute(stmt).scalars().all()

    out: list[OrgSummary] = []
    for org in orgs:
        branch_count = db.scalar(
            select(func.count(Branch.id)).where(Branch.organization_id == org.id)
        ) or 0
        user_count = db.scalar(
            select(func.count(User.id)).where(User.organization_id == org.id)
        ) or 0
        out.append(
            OrgSummary(
                id=org.id,
                name=org.name,
                slug=org.slug,
                business_type=org.business_type.value if hasattr(org.business_type, "value") else str(org.business_type),
                status=org.status.value if hasattr(org.status, "value") else str(org.status),
                plan=_plan_for(org),
                branch_count=branch_count,
                user_count=user_count,
                created_at=org.created_at,
            )
        )
    return out


@router.get("/organizations/{org_id}", response_model=OrgDetail)
def get_organization_detail(
    org_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
) -> OrgDetail:
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    branches = db.execute(
        select(Branch).where(Branch.organization_id == org.id).order_by(Branch.name)
    ).scalars().all()

    users = db.execute(
        select(User).where(User.organization_id == org.id).order_by(User.created_at)
    ).scalars().all()

    owner = next((u for u in users if u.role.value == "OWNER"), None)

    return OrgDetail(
        id=org.id,
        name=org.name,
        slug=org.slug,
        business_type=org.business_type.value if hasattr(org.business_type, "value") else str(org.business_type),
        status=org.status.value if hasattr(org.status, "value") else str(org.status),
        plan=_plan_for(org),
        branch_count=len(branches),
        user_count=len(users),
        created_at=org.created_at,
        phone=org.phone,
        email=org.email,
        tax_pin=org.tax_pin,
        trial_ends_at=org.trial_ends_at,
        grace_period_ends_at=org.grace_period_ends_at,
        owner_name=owner.full_name if owner else None,
        owner_email=owner.email if owner else None,
        branches=[
            {
                "id": str(b.id),
                "name": b.name,
                "code": b.code,
                "is_warehouse": b.is_warehouse,
            }
            for b in branches
        ],
        users=[
            {
                "id": str(u.id),
                "full_name": u.full_name,
                "email": u.email,
                "role": u.role.value,
                "is_active": u.is_active,
            }
            for u in users
        ],
    )


# ---------------------------------------------------------------------------
# Suspend / Reactivate
# ---------------------------------------------------------------------------
@router.post("/organizations/{org_id}/suspend")
def suspend_org(
    org_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    org.status = OrganizationStatus.SUSPENDED
    db.commit()
    return {"status": "suspended", "org_id": str(org.id)}


@router.post("/organizations/{org_id}/reactivate")
def reactivate_org(
    org_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    org.status = OrganizationStatus.ACTIVE
    db.commit()
    return {"status": "active", "org_id": str(org.id)}


# ---------------------------------------------------------------------------
# Onboarding
# ---------------------------------------------------------------------------
import random
import string
import uuid
from datetime import date

from pydantic import BaseModel, Field
from app.core.security import hash_password
from app.models.enums import Role
from app.models.subscription import Subscription, SubscriptionPlan
from app.models.subscription import SubscriptionSettings
from app.services.subscription_service import ensure_upcoming_payment_request


class OnboardOrgRequest(BaseModel):
    organization_name: str = Field(..., min_length=2, max_length=150)
    organization_code: str = Field(..., min_length=2, max_length=50)
    business_type: str = "GENERAL_RETAIL"

    contact_phone: str | None = Field(None, max_length=50)
    contact_email: str | None = Field(None, max_length=150)
    country: str | None = Field(None, max_length=100)
    city: str | None = Field(None, max_length=100)

    branch_name: str = Field("Main Branch", min_length=2, max_length=150)
    branch_code: str = Field("MAIN", min_length=2, max_length=50)
    branch_address: str | None = Field(None, max_length=250)
    branch_phone: str | None = Field(None, max_length=50)

    owner_full_name: str = Field(..., min_length=2, max_length=150)
    owner_username: str = Field(..., min_length=3, max_length=100)

    start_trial: bool = True
    trial_days: int = Field(30, ge=1, le=365)
    grace_period_days: int = Field(0, ge=0, le=90)

    plan_id: str | None = None


@router.post("/onboard")
def onboard_organization(
    payload: OnboardOrgRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.branch import Branch
    from app.models.enums import BusinessType

    existing = db.execute(
        select(Organization).where(Organization.slug == payload.organization_code.lower())
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(400, "Organization code already in use")

    existing_owner = db.execute(
        select(User).where(User.email == payload.owner_username.lower())
    ).scalar_one_or_none()
    if existing_owner:
        raise HTTPException(400, "Owner username already in use")

    try:
        business_type_enum = BusinessType(payload.business_type)
    except ValueError:
        business_type_enum = BusinessType.GENERAL_RETAIL

    # Auto-enable barcode_mode for supermarkets and pharmacies
    default_barcode_mode = business_type_enum.value in ["SUPERMARKET", "PHARMACY"]

    org = Organization(
        name=payload.organization_name,
        slug=payload.organization_code.lower(),
        business_type=business_type_enum,
        status=OrganizationStatus.TRIAL if payload.start_trial else OrganizationStatus.ACTIVE,
        phone=payload.contact_phone,
        email=payload.contact_email,
        trial_ends_at=(
            datetime.now(timezone.utc) + timedelta(days=payload.trial_days)
            if payload.start_trial else None
        ),
        settings={"barcode_mode": default_barcode_mode},  # <--- Auto-enable for supermarket/pharmacy
    )
    db.add(org)
    db.flush()

    branch = Branch(
        organization_id=org.id,
        name=payload.branch_name,
        code=payload.branch_code.upper(),
        is_warehouse=False,
    )
    db.add(branch)
    db.flush()

    pin = "".join(random.choices(string.digits, k=4))
    owner = User(
        organization_id=org.id,
        email=payload.owner_username.lower(),
        full_name=payload.owner_full_name,
        password_hash=hash_password(pin),
        role=Role.OWNER,
        is_active=True,
        is_platform_admin=False,
        branch_id=branch.id,
        requires_password_change=True,
        phone=payload.contact_phone,
    )
    db.add(owner)
    db.flush()

    trial_started = False
    if payload.start_trial:
        if payload.plan_id:
            plan = db.get(SubscriptionPlan, payload.plan_id)
        else:
            plan = db.execute(
                select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.price)
            ).scalars().first()

        if plan:
            sub = Subscription(
                organization_id=org.id,
                plan_id=plan.id,
                status="TRIAL",
                is_trial=True,
                start_date=date.today(),
                expiry_date=date.today() + timedelta(days=payload.trial_days),
                grace_period_days=payload.grace_period_days,
            )
            db.add(sub)
            trial_started = True

    db.commit()
    db.refresh(org)
    db.refresh(branch)
    db.refresh(owner)

    return {
        "organization": {
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "status": org.status.value,
            "barcode_mode": default_barcode_mode,  # <--- Return it
        },
        "branch": {
            "id": str(branch.id),
            "name": branch.name,
            "code": branch.code,
        },
        "owner": {
            "id": str(owner.id),
            "email": owner.email,
            "full_name": owner.full_name,
            "role": owner.role.value,
        },
        "credentials": {
            "username": owner.email,
            "temporary_pin": pin,
            "expires_in_minutes": 30,
            "warning": "Give these credentials to the owner securely. The PIN will not be displayed again.",
        },
        "trial_started": trial_started,
    }


# ---------------------------------------------------------------------------
# Platform Users (read-only across all orgs)
# ---------------------------------------------------------------------------
class PlatformUserRow(BaseModel):
    id: UUID
    full_name: str
    email: str
    role: str
    organization_id: UUID
    organization_name: str | None
    branch_id: UUID | None
    is_active: bool
    is_platform_admin: bool
    created_at: datetime


@router.get("/users", response_model=List[PlatformUserRow])
def list_platform_users(
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    active_only: bool = Query(False),
    limit: int = Query(500, ge=1, le=2000),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
) -> List[PlatformUserRow]:
    stmt = select(User).order_by(User.created_at.desc())

    if search:
        stmt = stmt.where(
            (User.full_name.ilike(f"%{search}%")) | (User.email.ilike(f"%{search}%"))
        )
    if role:
        stmt = stmt.where(User.role == role)
    if active_only:
        stmt = stmt.where(User.is_active.is_(True))

    stmt = stmt.limit(limit)
    users = db.execute(stmt).scalars().all()

    org_cache: dict = {}
    out = []
    for u in users:
        if u.organization_id not in org_cache:
            org = db.get(Organization, u.organization_id)
            org_cache[u.organization_id] = org.name if org else None
        out.append(
            PlatformUserRow(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                organization_id=u.organization_id,
                organization_name=org_cache[u.organization_id],
                branch_id=u.branch_id,
                is_active=u.is_active,
                is_platform_admin=u.is_platform_admin,
                created_at=u.created_at,
            )
        )
    return out


# ---------------------------------------------------------------------------
# Audit Log
# ---------------------------------------------------------------------------
class AuditRow(BaseModel):
    id: UUID
    action: str
    organization_id: Optional[UUID]
    organization_name: Optional[str]
    actor_name: Optional[str]
    entity_type: Optional[str]
    entity_id: Optional[str]
    description: Optional[str]
    created_at: datetime


@router.get("/audit")
def list_audit(
    action: Optional[str] = Query(None),
    organization_id: Optional[UUID] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.audit_log import AuditLog
    from datetime import datetime as dt

    stmt = select(AuditLog).order_by(AuditLog.created_at.desc())
    count_stmt = select(func.count()).select_from(AuditLog)

    filters = []
    if action:
        filters.append(AuditLog.action == action)
    if organization_id:
        filters.append(AuditLog.organization_id == organization_id)
    if start_date:
        try:
            sd = dt.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            filters.append(AuditLog.created_at >= sd)
        except ValueError:
            pass
    if end_date:
        try:
            ed = dt.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            ed = ed.replace(hour=23, minute=59, second=59)
            filters.append(AuditLog.created_at <= ed)
        except ValueError:
            pass

    if filters:
        stmt = stmt.where(*filters)
        count_stmt = count_stmt.where(*filters)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(stmt.offset(offset).limit(limit)).scalars().all()

    org_cache = {}
    user_cache = {}
    out = []
    for r in rows:
        if r.organization_id and r.organization_id not in org_cache:
            org = db.get(Organization, r.organization_id)
            org_cache[r.organization_id] = org.name if org else None

        actor_name = None
        if r.actor_user_id:
            if r.actor_user_id not in user_cache:
                u = db.get(User, r.actor_user_id)
                user_cache[r.actor_user_id] = u.full_name if u else None
            actor_name = user_cache[r.actor_user_id]

        out.append({
            "id": str(r.id),
            "action": r.action.value if hasattr(r.action, "value") else str(r.action),
            "organization_id": str(r.organization_id) if r.organization_id else None,
            "organization_name": org_cache.get(r.organization_id) if r.organization_id else None,
            "actor_name": actor_name,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "description": getattr(r, "description", None),
            "created_at": r.created_at.isoformat(),
        })

    return {"total": total, "rows": out}


@router.get("/audit/actions")
def list_audit_actions(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.audit_log import AuditLog
    rows = db.execute(select(AuditLog.action).distinct()).scalars().all()
    return sorted([a.value if hasattr(a, "value") else str(a) for a in rows])


@router.get("/audit/organizations")
def list_audit_orgs(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.audit_log import AuditLog
    org_ids = db.execute(
        select(AuditLog.organization_id).where(AuditLog.organization_id.isnot(None)).distinct()
    ).scalars().all()

    orgs = []
    for oid in org_ids:
        org = db.get(Organization, oid)
        if org:
            orgs.append({"id": str(org.id), "name": org.name})
    orgs.sort(key=lambda x: x["name"])
    return orgs


# ---------------------------------------------------------------------------
# System Health
# ---------------------------------------------------------------------------
@router.get("/system-health")
def system_health(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.audit_log import AuditLog
    from app.models.subscription import SubscriptionPayment, Subscription, SubscriptionPlan
    from app.models.branch import Branch

    twenty_four_hours_ago = datetime.now(timezone.utc) - timedelta(hours=24)

    tables = {
        "organizations": db.scalar(select(func.count(Organization.id))) or 0,
        "branches": db.scalar(select(func.count(Branch.id))) or 0,
        "users": db.scalar(select(func.count(User.id))) or 0,
        "subscriptions": db.scalar(select(func.count(Subscription.id))) or 0,
        "plans": db.scalar(select(func.count(SubscriptionPlan.id))) or 0,
        "payments": db.scalar(select(func.count(SubscriptionPayment.id))) or 0,
        "audit_entries": db.scalar(select(func.count(AuditLog.id))) or 0,
    }

    last_audit = db.execute(
        select(AuditLog.created_at).order_by(AuditLog.created_at.desc()).limit(1)
    ).scalar_one_or_none()

    failed_logins_24h = db.scalar(
        select(func.count(AuditLog.id)).where(
            AuditLog.action == "LOGIN_FAILED",
            AuditLog.created_at >= twenty_four_hours_ago,
        )
    ) or 0

    rejected_payments_24h = db.scalar(
        select(func.count(SubscriptionPayment.id)).where(
            SubscriptionPayment.status == "REJECTED",
            SubscriptionPayment.reviewed_at >= twenty_four_hours_ago,
        )
    ) or 0

    return {
        "tables": tables,
        "last_audit_at": last_audit.isoformat() if last_audit else None,
        "server_time": datetime.now(timezone.utc).isoformat(),
        "failed_logins_24h": failed_logins_24h,
        "rejected_payments_24h": rejected_payments_24h,
    }


# ---------------------------------------------------------------------------
# Reset Owner Password
# ---------------------------------------------------------------------------
import random as _random
import string as _string
from app.core.security import hash_password as _hash_password


class OwnerResetResponse(BaseModel):
    owner_id: str
    owner_name: str
    owner_email: str
    temporary_pin: str
    message: str


@router.post("/organizations/{org_id}/reset-owner-password", response_model=OwnerResetResponse)
def reset_owner_password(
    org_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    owner = db.execute(
        select(User).where(
            User.organization_id == org.id,
            User.role == Role.OWNER,
        ).limit(1)
    ).scalar_one_or_none()

    if not owner:
        raise HTTPException(404, "Owner account not found for this organization")

    pin = "".join(_random.choices(_string.digits, k=4))

    owner.password_hash = _hash_password(pin)
    owner.requires_password_change = True
    owner.token_version = (owner.token_version or 0) + 1
    owner.is_active = True

    db.commit()
    db.refresh(owner)

    return OwnerResetResponse(
        owner_id=str(owner.id),
        owner_name=owner.full_name,
        owner_email=owner.email,
        temporary_pin=pin,
        message="Share this PIN with the owner. They must log in and set a new password. The PIN expires on first use.",
    )


# ---------------------------------------------------------------------------
# Edit Organization
# ---------------------------------------------------------------------------
class OrgUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    slug: Optional[str] = Field(None, min_length=2, max_length=120)
    business_type: Optional[str] = None
    status: Optional[str] = None
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=200)
    tax_pin: Optional[str] = Field(None, max_length=40)


@router.patch("/organizations/{org_id}")
def update_organization(
    org_id: UUID,
    payload: OrgUpdateRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from app.models.enums import BusinessType
    from sqlalchemy.exc import IntegrityError

    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    update = payload.model_dump(exclude_unset=True)

    if "business_type" in update and update["business_type"] is not None:
        try:
            update["business_type"] = BusinessType(update["business_type"])
        except ValueError:
            raise HTTPException(400, f"Invalid business_type: {update['business_type']}")

    if "status" in update and update["status"] is not None:
        try:
            update["status"] = OrganizationStatus(update["status"])
        except ValueError:
            raise HTTPException(400, f"Invalid status: {update['status']}")

    if "slug" in update and update["slug"] and update["slug"].lower() != org.slug:
        new_slug = update["slug"].lower()
        conflict = db.execute(
            select(Organization).where(
                Organization.slug == new_slug,
                Organization.id != org_id,
            )
        ).scalar_one_or_none()
        if conflict:
            raise HTTPException(409, "Slug already in use by another organization")
        update["slug"] = new_slug

    for field, value in update.items():
        setattr(org, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Update failed due to a data conflict")

    db.refresh(org)
    return {"status": "success", "org_id": str(org.id)}


# ---------------------------------------------------------------------------
# Edit Owner
# ---------------------------------------------------------------------------
class OwnerUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=200)
    email: Optional[str] = Field(None, min_length=3, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)


@router.patch("/organizations/{org_id}/owner")
def update_owner(
    org_id: UUID,
    payload: OwnerUpdateRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    from sqlalchemy.exc import IntegrityError

    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    owner = db.execute(
        select(User).where(
            User.organization_id == org.id,
            User.role == Role.OWNER,
        ).limit(1)
    ).scalar_one_or_none()

    if not owner:
        raise HTTPException(404, "Owner account not found for this organization")

    update = payload.model_dump(exclude_unset=True)

    if "email" in update and update["email"]:
        new_email = update["email"].strip().lower()
        if new_email != owner.email:
            conflict = db.execute(
                select(User).where(
                    User.email == new_email,
                    User.id != owner.id,
                )
            ).scalar_one_or_none()
            if conflict:
                raise HTTPException(409, "Email already in use by another user")
            update["email"] = new_email

    for field, value in update.items():
        setattr(owner, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Update failed due to a data conflict")

    db.refresh(owner)
    return {
        "status": "success",
        "owner_id": str(owner.id),
        "full_name": owner.full_name,
        "email": owner.email,
    }


# ---------------------------------------------------------------------------
# Feature Flags (barcode_mode, etc.)
# ---------------------------------------------------------------------------
class OrganizationFeatureFlags(BaseModel):
    barcode_mode: Optional[bool] = None


@router.patch("/organizations/{org_id}/features")
def update_organization_features(
    org_id: UUID,
    payload: OrganizationFeatureFlags,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    """Toggle per-org feature flags (e.g. barcode_mode)."""
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    current = dict(org.settings or {})
    if payload.barcode_mode is not None:
        current["barcode_mode"] = payload.barcode_mode
    org.settings = current
    db.commit()
    db.refresh(org)

    return {
        "status": "success",
        "org_id": str(org.id),
        "barcode_mode": bool(current.get("barcode_mode", False)),
    }


@router.get("/organizations/{org_id}/features")
def get_organization_features(
    org_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_platform_admin),
):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    settings = org.settings or {}
    return {
        "org_id": str(org.id),
        "barcode_mode": bool(settings.get("barcode_mode", False)),
        "business_type": org.business_type.value if hasattr(org.business_type, "value") else str(org.business_type),
    }