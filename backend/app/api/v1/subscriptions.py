from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.database import get_db
from app.models.audit_log import AuditAction
from app.models.enums import OrganizationStatus, Role
from app.models.organization import Organization
from app.models.subscription import (
    PlatformSettings, Subscription, SubscriptionPayment,
    SubscriptionPlan, SubscriptionSettings,
)
from app.models.user import User
from app.schemas.subscription import (
    PaymentRequestCreate, PaymentReviewInput, PaymentSubmitInput,
    PlanCreate, PlanRead, PlatformSettingsRead, PlatformSettingsUpdate,
    SubscriptionPaymentRead, SubscriptionRead, SubscriptionStatus,
)
from app.services.audit import log_audit
from app.services.platform_settings_service import build_payment_instructions, get_platform_settings
from app.services.subscription_service import ensure_upcoming_payment_request

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


# ===========================================================================
# Helpers
# ===========================================================================
def _compute_state(sub: Subscription | None, org: Organization) -> SubscriptionStatus:
    today = date.today()

    if org.status == OrganizationStatus.SUSPENDED:
        return SubscriptionStatus(
            state="LOCKED", days_remaining=0, expiry_date=None,
            is_operational=False, plan_name=None, pending_request=None,
        )
    if org.status == OrganizationStatus.CANCELLED:
        return SubscriptionStatus(
            state="CANCELLED", days_remaining=0, expiry_date=None,
            is_operational=False, plan_name=None, pending_request=None,
        )

    if not sub:
        if org.trial_ends_at:
            days = (org.trial_ends_at.date() - today).days
            return SubscriptionStatus(
                state="TRIAL" if days > 5 else ("TRIAL_EXPIRING_SOON" if days >= 0 else "TRIAL_EXPIRED"),
                days_remaining=max(days, 0), expiry_date=org.trial_ends_at.date(),
                is_operational=days >= 0, plan_name=None, pending_request=None,
            )
        return SubscriptionStatus(
            state="TRIAL_EXPIRED", days_remaining=0, expiry_date=None,
            is_operational=False, plan_name=None, pending_request=None,
        )

    days_left = (sub.expiry_date - today).days
    plan_name = sub.plan.name if sub.plan else None

    if sub.is_trial or sub.status == "TRIAL":
        state = "TRIAL" if days_left > 5 else ("TRIAL_EXPIRING_SOON" if days_left >= 0 else "TRIAL_EXPIRED")
        return SubscriptionStatus(
            state=state, days_remaining=max(days_left, 0),
            expiry_date=sub.expiry_date, is_operational=days_left >= 0,
            plan_name=plan_name, pending_request=None,
        )

    if sub.status == "CANCELLED":
        return SubscriptionStatus(
            state="CANCELLED", days_remaining=0, expiry_date=sub.expiry_date,
            is_operational=False, plan_name=plan_name, pending_request=None,
        )

    if days_left > 5:
        return SubscriptionStatus(
            state="ACTIVE", days_remaining=days_left, expiry_date=sub.expiry_date,
            is_operational=True, plan_name=plan_name, pending_request=None,
        )
    if days_left >= 0:
        return SubscriptionStatus(
            state="EXPIRING_SOON", days_remaining=days_left, expiry_date=sub.expiry_date,
            is_operational=True, plan_name=plan_name, pending_request=None,
        )
    if days_left >= -sub.grace_period_days:
        return SubscriptionStatus(
            state="GRACE", days_remaining=days_left, expiry_date=sub.expiry_date,
            is_operational=True, plan_name=plan_name, pending_request=None,
        )
    return SubscriptionStatus(
        state="LOCKED", days_remaining=days_left, expiry_date=sub.expiry_date,
        is_operational=False, plan_name=plan_name, pending_request=None,
    )


def _get_current_subscription(db: Session, org_id: UUID) -> Optional[Subscription]:
    return db.execute(
        select(Subscription).where(
            Subscription.organization_id == org_id,
        ).order_by(Subscription.created_at.desc())
    ).scalars().first()


# ===========================================================================
# Plans (admin CRUD + public read) — listener auto-audits all writes
# ===========================================================================
@router.get("/plans", response_model=List[PlanRead])
def list_plans(
    active_only: bool = Query(True),
    db: Session = Depends(get_db),
    _user: User = Depends(deps.get_current_user),
):
    stmt = select(SubscriptionPlan)
    if active_only:
        stmt = stmt.where(SubscriptionPlan.is_active.is_(True))
    return db.execute(stmt.order_by(SubscriptionPlan.price)).scalars().all()


@router.post("/plans", response_model=PlanRead)
def create_plan(
    payload: PlanCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(deps.require_platform_admin),
):
    plan = SubscriptionPlan(**payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


@router.put("/plans/{plan_id}", response_model=PlanRead)
def update_plan(
    plan_id: UUID,
    payload: PlanCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(deps.require_platform_admin),
):
    plan = db.get(SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    for k, v in payload.model_dump().items():
        setattr(plan, k, v)
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/plans/{plan_id}/activate", response_model=PlanRead)
def activate_plan(plan_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(deps.require_platform_admin)):
    plan = db.get(SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    plan.is_active = True
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/plans/{plan_id}/deactivate", response_model=PlanRead)
def deactivate_plan(plan_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(deps.require_platform_admin)):
    plan = db.get(SubscriptionPlan, plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")
    plan.is_active = False
    db.commit()
    db.refresh(plan)
    return plan


# ===========================================================================
# Platform Settings (M-Pesa receiver) — listener auto-audits
# ===========================================================================
@router.get("/admin/payment-config", response_model=PlatformSettingsRead)
def get_payment_config(
    db: Session = Depends(get_db),
    _admin: User = Depends(deps.require_platform_admin),
):
    settings = db.execute(select(PlatformSettings)).scalars().first()
    if not settings:
        settings = PlatformSettings()
        db.add(settings)
        db.commit()
        db.refresh(settings)
    return settings


@router.put("/admin/payment-config", response_model=PlatformSettingsRead)
def update_payment_config(
    payload: PlatformSettingsUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.require_platform_admin),
):
    settings = db.execute(select(PlatformSettings)).scalars().first()
    if not settings:
        settings = PlatformSettings()
        db.add(settings)
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(settings, k, v)
    settings.updated_by_user_id = current_user.id
    db.commit()
    db.refresh(settings)
    return settings


# ===========================================================================
# Tenant-side: subscription status, payment request, submit payment
# ===========================================================================
@router.get("/status", response_model=SubscriptionStatus)
def my_subscription_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")
    sub = _get_current_subscription(db, org.id)
    status = _compute_state(sub, org)

    pending = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
            SubscriptionPayment.status.in_(["AWAITING_PAYMENT", "PENDING_REVIEW"]),
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()
    if pending:
        status.pending_request = SubscriptionPaymentRead.model_validate(pending)
    return status


@router.get("/my/payment-request", response_model=Optional[SubscriptionPaymentRead])
def my_payment_request(
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    org = db.get(Organization, current_user.organization_id)
    pending = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
            SubscriptionPayment.status.in_(["AWAITING_PAYMENT", "PENDING_REVIEW"]),
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()
    return SubscriptionPaymentRead.model_validate(pending) if pending else None


@router.get("/my/payment-history", response_model=List[SubscriptionPaymentRead])
def my_payment_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    rows = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == current_user.organization_id,
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalars().all()
    return [SubscriptionPaymentRead.model_validate(r) for r in rows]


@router.post("/my/payment", response_model=SubscriptionPaymentRead)
def submit_payment(
    payload: PaymentSubmitInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    org = db.get(Organization, current_user.organization_id)
    payment = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
            SubscriptionPayment.status == "AWAITING_PAYMENT",
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()
    if not payment:
        raise HTTPException(400, "No pending payment request. Contact platform support.")

    if abs(float(payload.amount_submitted) - float(payment.expected_amount)) > 0.01:
        raise HTTPException(400, f"Amount must match KES {payment.expected_amount}")

    dup = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.payment_reference == payload.payment_reference,
            SubscriptionPayment.organization_id != org.id,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(400, "Payment reference already used")

    payment.amount_submitted = payload.amount_submitted
    payment.payment_reference = payload.payment_reference
    payment.status = "PENDING_REVIEW"
    payment.submitted_at = datetime.now(timezone.utc)
    payment.submitted_by_user_id = current_user.id

    # KEEP — listener just says "Updated SubscriptionPayment 'x'"; we want the amount + ref
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=org.id,
        actor_user_id=current_user.id,
        entity_type="SubscriptionPayment",
        entity_id=str(payment.id),
        description=f"Payment submitted — KES {payload.amount_submitted} ref {payload.payment_reference}",
    )
    db.commit()
    db.refresh(payment)
    return payment


# ===========================================================================
# Admin-side: create payment request, list, review, approve/reject
# ===========================================================================
@router.post("/admin/organizations/{org_id}/payment-request", response_model=SubscriptionPaymentRead)
def create_payment_request(
    org_id: UUID,
    payload: PaymentRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.require_platform_admin),
):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    existing = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org_id,
            SubscriptionPayment.status.in_(["AWAITING_PAYMENT", "PENDING_REVIEW"]),
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(400, f"An open payment request already exists ({existing.status})")

    plan = db.get(SubscriptionPlan, payload.plan_id)
    if not plan:
        raise HTTPException(404, "Plan not found")

    payment = SubscriptionPayment(
        organization_id=org_id,
        plan_id=payload.plan_id,
        status="AWAITING_PAYMENT",
        expected_amount=payload.agreed_amount,
        duration_days=payload.duration_days or plan.duration_days,
        payment_method=payload.payment_method,
    )
    db.add(payment)

    # KEEP — listener doesn't have access to org.name at insert time
    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=org_id,
        actor_user_id=current_user.id,
        entity_type="SubscriptionPayment",
        entity_id=str(payment.id),
        description=f"Payment request created for {org.name} — KES {payload.agreed_amount}",
    )
    db.commit()
    db.refresh(payment)
    return payment


@router.get("/admin/payments")
def admin_list_payments(
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _admin: User = Depends(deps.require_platform_admin),
):
    stmt = select(SubscriptionPayment)
    if status_filter:
        stmt = stmt.where(SubscriptionPayment.status == status_filter)
    stmt = stmt.order_by(SubscriptionPayment.created_at.desc()).limit(limit)
    rows = db.execute(stmt).scalars().all()

    out = []
    for p in rows:
        org = db.get(Organization, p.organization_id)
        plan = db.get(SubscriptionPlan, p.plan_id) if p.plan_id else None
        owner = None
        if org:
            owner = db.execute(
                select(User).where(
                    User.organization_id == org.id,
                    User.role == "OWNER",
                ).limit(1)
            ).scalar_one_or_none()

        out.append({
            "id": str(p.id),
            "organization_id": str(p.organization_id),
            "organization_name": org.name if org else "Unknown",
            "organization_slug": org.slug if org else None,
            "owner_name": owner.full_name if owner else None,
            "owner_email": owner.email if owner else None,
            "plan_name": plan.name if plan else None,
            "subscription_id": str(p.subscription_id) if p.subscription_id else None,
            "plan_id": str(p.plan_id) if p.plan_id else None,
            "status": p.status,
            "expected_amount": str(p.expected_amount),
            "amount_submitted": str(p.amount_submitted) if p.amount_submitted else None,
            "duration_days": p.duration_days,
            "payment_method": p.payment_method,
            "payment_reference": p.payment_reference,
            "submitted_at": p.submitted_at.isoformat() if p.submitted_at else None,
            "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None,
            "review_message": p.review_message,
            "created_at": p.created_at.isoformat(),
        })

    return out


@router.post("/admin/payments/{payment_id}/approve", response_model=SubscriptionRead)
def approve_payment(
    payment_id: UUID,
    review: PaymentReviewInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.require_platform_admin),
):
    payment = db.get(SubscriptionPayment, payment_id)
    if not payment:
        raise HTTPException(404, "Payment not found")
    if payment.status != "PENDING_REVIEW":
        raise HTTPException(400, "Only PENDING_REVIEW payments can be reviewed")

    if review.action == "reject":
        payment.status = "REJECTED"
        payment.reviewed_by_user_id = current_user.id
        payment.reviewed_at = datetime.now(timezone.utc)
        payment.review_message = review.review_message

        # KEEP — we need the rejection reason
        log_audit(
            db,
            action=AuditAction.UPDATE,
            organization_id=payment.organization_id,
            actor_user_id=current_user.id,
            entity_type="SubscriptionPayment",
            entity_id=str(payment.id),
            description=f"Payment rejected — reason: {review.review_message or 'unspecified'}",
        )
        db.commit()
        return None

    # Approve → create new subscription
    plan = db.get(SubscriptionPlan, payment.plan_id) if payment.plan_id else None
    if not plan:
        raise HTTPException(400, "Payment has no valid plan")

    org = db.get(Organization, payment.organization_id)
    today = date.today()
    duration = payment.duration_days or plan.duration_days

    prev_sub = _get_current_subscription(db, org.id)
    if prev_sub and not prev_sub.is_trial and prev_sub.expiry_date >= today:
        start = prev_sub.expiry_date
        if prev_sub.status == "TRIAL" or prev_sub.is_trial:
            prev_sub.status = "CONVERTED"
        else:
            prev_sub.status = "RENEWED"
    else:
        start = today

    new_sub = Subscription(
        organization_id=org.id,
        plan_id=plan.id,
        status="ACTIVE",
        is_trial=False,
        start_date=start,
        expiry_date=start + timedelta(days=duration),
        grace_period_days=7,
        amount_paid=payment.amount_submitted or payment.expected_amount,
        payment_method=payment.payment_method,
        payment_reference=payment.payment_reference,
        paid_at=datetime.now(timezone.utc),
        activated_by_user_id=current_user.id,
    )
    db.add(new_sub)

    payment.status = "RECEIVED"
    payment.subscription_id = new_sub.id
    payment.reviewed_by_user_id = current_user.id
    payment.reviewed_at = datetime.now(timezone.utc)
    payment.review_message = review.review_message

    # KEEP — includes the amount, reference, and org name in one row
    org_name_for_audit = org.name if org else "unknown"
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=payment.organization_id,
        actor_user_id=current_user.id,
        entity_type="SubscriptionPayment",
        entity_id=str(payment.id),
        description=f"Payment {payment.payment_reference or '(no ref)'} approved — KES {payment.amount_submitted} for {org_name_for_audit}",
    )

    if org.status in (OrganizationStatus.TRIAL, OrganizationStatus.SUSPENDED):
        org.status = OrganizationStatus.ACTIVE

    db.commit()
    db.refresh(new_sub)
    return new_sub


@router.get("/my/billing-page")
def my_billing_page(
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """One-shot payload for the tenant billing page."""
    org = db.get(Organization, current_user.organization_id)
    if not org:
        raise HTTPException(404, "Organization not found")

    ensure_upcoming_payment_request(db, org.id)
    db.commit()

    sub = _get_current_subscription(db, org.id)
    status = _compute_state(sub, org)

    pending = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
            SubscriptionPayment.status.in_(["AWAITING_PAYMENT", "PENDING_REVIEW", "REJECTED"]),
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()

    settings = get_platform_settings(db)
    instructions = None
    if pending and settings:
        instructions = build_payment_instructions(
            settings,
            amount=pending.expected_amount,
            duration_days=pending.duration_days,
        )

    history = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
        ).order_by(SubscriptionPayment.created_at.desc()).limit(20)
    ).scalars().all()

    return {
        "status": status.model_dump(mode="json"),
        "current_subscription": SubscriptionRead.model_validate(sub).model_dump(mode="json") if sub else None,
        "pending_request": SubscriptionPaymentRead.model_validate(pending).model_dump(mode="json") if pending else None,
        "instructions": instructions,
        "history": [SubscriptionPaymentRead.model_validate(h).model_dump(mode="json") for h in history],
    }


@router.post("/my/payment/resubmit", response_model=SubscriptionPaymentRead)
def resubmit_payment(
    payload: PaymentSubmitInput,
    db: Session = Depends(get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """Resubmit a rejected payment with a new reference."""
    org = db.get(Organization, current_user.organization_id)
    payment = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == org.id,
            SubscriptionPayment.status == "REJECTED",
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()
    if not payment:
        raise HTTPException(400, "No rejected payment to resubmit")

    if abs(float(payload.amount_submitted) - float(payment.expected_amount)) > 0.01:
        raise HTTPException(400, f"Amount must match KES {payment.expected_amount}")

    dup = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.payment_reference == payload.payment_reference,
            SubscriptionPayment.organization_id != org.id,
        )
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(400, "Payment reference already used")

    payment.amount_submitted = payload.amount_submitted
    payment.payment_reference = payload.payment_reference
    payment.status = "PENDING_REVIEW"
    payment.submitted_at = datetime.now(timezone.utc)
    payment.submitted_by_user_id = current_user.id
    payment.reviewed_by_user_id = None
    payment.reviewed_at = None
    payment.review_message = None

    # KEEP — resubmission after rejection deserves its own log line
    log_audit(
        db,
        action=AuditAction.UPDATE,
        organization_id=org.id,
        actor_user_id=current_user.id,
        entity_type="SubscriptionPayment",
        entity_id=str(payment.id),
        description=f"Payment resubmitted — KES {payload.amount_submitted} ref {payload.payment_reference}",
    )
    db.commit()
    db.refresh(payment)
    return payment