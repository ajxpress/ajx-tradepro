from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer,
    Numeric, String, Text, UniqueConstraint, text
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin


class SubscriptionPlan(Base):
    """Catalog of plans (Starter, Pro, Enterprise, etc.). Global to the platform."""
    __tablename__ = "subscription_plans"

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    subscriptions = relationship("Subscription", back_populates="plan")


class Subscription(Base, TenantMixin):
    """Each activation/renewal = a new Subscription row (append-only history)."""
    __tablename__ = "subscriptions"

    plan_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="TRIAL", index=True
    )  # TRIAL, ACTIVE, GRACE, LOCKED, CANCELLED, CONVERTED, RENEWED
    is_trial: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    grace_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=7)

    amount_paid: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    payment_method: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    payment_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    activated_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    plan = relationship("SubscriptionPlan", back_populates="subscriptions")
    payments = relationship("SubscriptionPayment", back_populates="subscription")


class SubscriptionPayment(Base, TenantMixin):
    """A negotiated payment request + submission + review.

    Lifecycle: AWAITING_PAYMENT → PENDING_REVIEW → RECEIVED / REJECTED
    Rejected can be resubmitted (back to PENDING_REVIEW).
    AWAITING_PAYMENT or PENDING_REVIEW can be CANCELLED.
    """
    __tablename__ = "subscription_payments"
    __table_args__ = (
        UniqueConstraint("organization_id", "payment_reference", name="uq_payment_reference_per_org"),
    )

    subscription_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    plan_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="SET NULL"), nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="AWAITING_PAYMENT", index=True
    )  # AWAITING_PAYMENT, PENDING_REVIEW, RECEIVED, REJECTED, CANCELLED

    expected_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    amount_submitted: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    duration_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    payment_method: Mapped[str] = mapped_column(String(20), nullable=False, default="MPESA")
    payment_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    submitted_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    reviewed_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    review_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    subscription = relationship("Subscription", back_populates="payments")
    plan = relationship("SubscriptionPlan")


class SubscriptionSettings(Base):
    """Global trial configuration (single row)."""
    __tablename__ = "subscription_settings"

    trial_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    trial_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    trial_plan_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("subscription_plans.id", ondelete="SET NULL"), nullable=True
    )


class PlatformSettings(Base):
    """Global platform-level config: M-Pesa receiver, cancellation window."""
    __tablename__ = "platform_settings"

    mpesa_method: Mapped[str] = mapped_column(String(20), nullable=False, default="PAYBILL")
    mpesa_display_name: Mapped[str] = mapped_column(String(100), nullable=False, default="AJX TradePro")
    mpesa_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    mpesa_account_number: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    mpesa_instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payment_cancellation_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    updated_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )