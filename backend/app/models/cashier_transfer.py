"""Cashier drawer-to-drawer transfers.

A transfer moves physical cash from one cashier's drawer to another within
the same open DailySession. It is NOT a sale, NOT an expense, NOT a refund.
It exists to make cash handoffs auditable: when Cashier A gives Cashier B
KES 5,000 because B ran out of change, that move is recorded, attributed,
and reflected in both drawers' expected balances.

Financial effect (all within the SAME session):
  source_shift.expected_cash -= amount
  target_shift.expected_cash += amount
Net change to the branch's total cash on hand: 0.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class CashierTransfer(Base):
    """Drawer-to-drawer cash transfer.

    Inherits from app.models.base.Base, so this table has:
      - id           (from Base)
      - created_at   (from Base)
      - updated_at   (from Base)
      - organization_id (declared explicitly below — matches TenantMixin shape)

    FK conventions match CashierShift:
      organization_id → CASCADE (tenant deletion wipes the row)
      everything else → RESTRICT (preserve audit trail; don't silently orphan)
    """
    __tablename__ = "cashier_transfers"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("daily_sessions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_shift_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    target_shift_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")

    initiated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    initiated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    confirmed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_cashier_transfer_amount_positive"),
        CheckConstraint(
            "source_shift_id != target_shift_id",
            name="ck_cashier_transfer_distinct_shifts",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'CONFIRMED', 'CANCELLED')",
            name="ck_cashier_transfer_status",
        ),
        Index("ix_cashier_transfers_session_status", "session_id", "status"),
    )

    source_shift = relationship("CashierShift", foreign_keys=[source_shift_id])
    target_shift = relationship("CashierShift", foreign_keys=[target_shift_id])
    initiated_by = relationship("User", foreign_keys=[initiated_by_user_id])
    confirmed_by = relationship("User", foreign_keys=[confirmed_by_user_id])