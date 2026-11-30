"""Non-sale cash adjustments to a drawer or session.

These are single-sided ledger entries that affect cash on hand but are
neither a sale nor an expense:

  PETTY_CASH       — small cash spent on minor items (negative to drawer)
  BANK_DEPOSIT     — cash deposited to bank (negative to drawer)
  OWNER_DRAW       — owner withdraws cash (negative to drawer)
  CASH_INJECTION   — owner/manager adds cash for change (positive to drawer)
  OTHER            — anything else, requires reason

Sign convention: amount carries the sign.
  PETTY_CASH, BANK_DEPOSIT, OWNER_DRAW  → negative (cash out)
  CASH_INJECTION                        → positive (cash in)
  OTHER                                 → caller decides; `reason` is required

Unlike cashier_transfers, adjustments are NOT zero-sum across the branch.
A bank deposit physically removes cash from the business, so it reduces the
branch's expected cash on hand. That's why we don't use +/− pair rows.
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


class CashAdjustment(Base):
    """Signed cash adjustment — petty cash, deposit, owner draw, injection.

    Inherits from app.models.base.Base, so this table has:
      - id           (from Base)
      - created_at   (from Base)
      - updated_at   (from Base)
      - organization_id (declared explicitly below — matches TenantMixin shape)

    FK conventions match CashierShift:
      organization_id → CASCADE (tenant deletion wipes the row)
      everything else → RESTRICT / SET NULL (preserve audit trail)
    """
    __tablename__ = "cash_adjustments"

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
    session_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("daily_sessions.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    shift_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("cashier_shifts.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    adjustment_type: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    __table_args__ = (
        CheckConstraint(
            "adjustment_type IN ('PETTY_CASH', 'BANK_DEPOSIT', 'OWNER_DRAW', 'CASH_INJECTION', 'OTHER')",
            name="ck_cash_adjustment_type",
        ),
        CheckConstraint("amount != 0", name="ck_cash_adjustment_amount_nonzero"),
        Index("ix_cash_adjustments_session_shift", "session_id", "shift_id"),
    )

    shift = relationship("CashierShift", foreign_keys=[shift_id])
    recorded_by = relationship("User", foreign_keys=[recorded_by_user_id])