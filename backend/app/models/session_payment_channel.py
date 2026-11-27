"""
Per-session, per-payment-channel financial tracking.

One row per (session, payment channel). A payment channel is uniquely
identified by (branch_id, method, detail) where:
  - method  = PaymentMethod enum value (CASH, MPESA, CARD, BANK_TRANSFER, ...)
  - detail  = optional free-text provider detail e.g. "TILL", "PAYBILL", "POCHI"
              (comes from Payment.payment_method_detail)

This table is the source of truth for a session's financial reconciliation.
It is populated at open time (opening_balance) and updated at close time
(actual_balance, variance). Expected balance is always computed from actual
recorded movements (payments, refunds, expenses) — never stored stale.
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
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class SessionPaymentChannel(Base, TenantMixin):
    __tablename__ = "session_payment_channels"
    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "method",
            "detail_key",
            name="uq_session_payment_channel_session_method_detail",
        ),
    )

    session_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("daily_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # PaymentMethod enum value stored as string for forward-compat with new methods.
    # Kept as String(40) rather than SAEnum so that adding a new PaymentMethod
    # value does not require a DB enum migration.
    method: Mapped[str] = mapped_column(String(40), nullable=False, index=True)

    # Normalised detail (uppercase, trimmed). Empty string "" means "no detail"
    # (e.g. plain CASH). This is what makes the unique constraint work with NULLs.
    detail_key: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    # Original human-readable detail e.g. "Till 4117234". NULL = none.
    detail: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    # Opening
    opening_balance: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )

    # Closing (filled at close time)
    expected_balance: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    actual_balance: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    variance: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)

    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Helpful for debugging / audit — snapshot of what the algorithm computed
    # from raw movements at close time.
    computed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now()
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<SessionPaymentChannel session={self.session_id} "
            f"{self.method}/{self.detail_key} opening={self.opening_balance}>"
        )