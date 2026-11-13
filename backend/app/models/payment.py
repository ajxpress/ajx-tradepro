from datetime import datetime
from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin
from app.models.enums import PaymentMethod, PaymentStatus


class Payment(Base, TenantMixin):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_payments_org_idempotency"),
    )

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    method: Mapped[PaymentMethod] = mapped_column(
        SAEnum(PaymentMethod, name="payment_method_enum"), nullable=False
    )
    status: Mapped[PaymentStatus] = mapped_column(
        SAEnum(PaymentStatus, name="payment_status_enum"), nullable=False, default=PaymentStatus.INITIATED
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    change_given: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    # Provider reference (M-Pesa Receipt, Card Txn ID)
    payment_reference: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    payment_method_detail: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    # Idempotency for webhooks / retries
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)

    # Raw provider payload (for audit + debugging)
    provider_payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)

    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    actor_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class PaymentAllocation(Base, TenantMixin):
    __tablename__ = "payment_allocations"

    payment_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    amount_allocated: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)