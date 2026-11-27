"""
One row per STK push attempt. Created BEFORE calling Daraja; updated as
the callback and/or status query report results.

The corresponding Payment row is only created on CONFIRMED — so:
  - 'attempt' = MpesaAttempt (every try, incl. failures)
  - 'money'   = Payment (only when money actually moved)

Relationships:
  - Many MpesaAttempts can belong to one Order (retries).
  - At most one MpesaAttempt per Order has status CONFIRMED.
  - Each CONFIRMED MpesaAttempt has exactly one Payment row (via Payment.idempotency_key
    = 'mpesa:{checkout_request_id}').
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class MpesaAttempt(Base, TenantMixin):
    __tablename__ = "mpesa_attempts"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "checkout_request_id",
            name="uq_mpesa_attempt_org_checkout_id",
        ),
    )

    # Scope
    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # Attempt metadata
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    account_reference: Mapped[str] = mapped_column(String(50), nullable=False, default="AJX")

    # Channel chosen by cashier / branch config at time of attempt
    channel_type: Mapped[str] = mapped_column(String(20), nullable=False)  # TILL|PAYBILL|POCHI
    channel_id: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # links to branch.settings.payment_channels[i].id
    shortcode_used: Mapped[str] = mapped_column(String(20), nullable=False)
    account_number_used: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    # Daraja IDs (assigned after STK push returns)
    merchant_request_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    checkout_request_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)

    # Status lifecycle
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING", index=True
    )  # PENDING | SUCCESS | FAILED | CANCELLED | TIMEOUT | AMBIGUOUS | RECONCILIATION_REQUIRED

    # Result from callback or query
    result_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    result_desc: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    mpesa_receipt: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)

    # Provider payloads (redacted before storage — no phone/name/PII in raw_callback)
    request_payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    callback_payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    query_payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)

    # Who initiated it (cashier)
    initiated_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Timestamps
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )
    finalized_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_queried_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    query_count: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)

    # Link to Payment once confirmed
    payment_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("payments.id", ondelete="SET NULL"),
        nullable=True,
    )

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)