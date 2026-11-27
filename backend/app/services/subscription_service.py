"""Subscription business logic shared by tenant and admin routes."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.models.subscription import Subscription, SubscriptionPayment, SubscriptionPlan

AUTO_RENEW_THRESHOLD_DAYS = 7


def ensure_upcoming_payment_request(db: Session, organization_id) -> None:
    """Lazily generate an AWAITING_PAYMENT request if the current subscription
    is within the renewal threshold and no open request exists.

    Called from GET endpoints — no scheduler needed.
    """
    # Reject if there's already an open request
    open_request = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == organization_id,
            SubscriptionPayment.status.in_(["AWAITING_PAYMENT", "PENDING_REVIEW"]),
        )
    ).scalar_one_or_none()
    if open_request:
        return

    # Find the current subscription
    sub = db.execute(
        select(Subscription).where(
            Subscription.organization_id == organization_id,
            Subscription.status.in_(["TRIAL", "ACTIVE", "GRACE"]),
        ).order_by(Subscription.created_at.desc())
    ).scalar_one_or_none()
    if not sub:
        return

    # Expiry check
    today = date.today()
    days_to_expiry = (sub.expiry_date - today).days
    if days_to_expiry > AUTO_RENEW_THRESHOLD_DAYS:
        return
    if sub.status == "GRACE" and days_to_expiry < -sub.grace_period_days:
        # Already past grace — still generate, they need to renew
        pass

    # Find a plan to price against
    plan = None
    if sub.plan_id:
        plan = db.get(SubscriptionPlan, sub.plan_id)
    if not plan:
        plan = db.execute(
            select(SubscriptionPlan).where(SubscriptionPlan.is_active.is_(True)).order_by(SubscriptionPlan.price)
        ).scalars().first()
    if not plan:
        return

    # Amount/duration from previous payment, else from plan
    last_payment = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.organization_id == organization_id,
            SubscriptionPayment.status == "RECEIVED",
        ).order_by(SubscriptionPayment.created_at.desc())
    ).scalar_one_or_none()

    expected_amount = (
        last_payment.expected_amount if last_payment
        else plan.price
    )
    duration_days = (
        last_payment.duration_days if last_payment
        else plan.duration_days
    )

    request = SubscriptionPayment(
        organization_id=organization_id,
        subscription_id=sub.id,
        plan_id=plan.id,
        status="AWAITING_PAYMENT",
        expected_amount=expected_amount,
        duration_days=duration_days,
        payment_method="MPESA",
    )
    db.add(request)
    db.flush()