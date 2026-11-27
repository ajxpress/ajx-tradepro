"""
Centralised financial calculations for a daily session.

The golden rules:
  * Cash into drawer   = SUM(payment.amount - payment.change_given) where method=CASH & status=CONFIRMED
  * M-Pesa received    = SUM(payment.amount) where method=MPESA & status=CONFIRMED
    (change is not applicable — M-Pesa never gives change)
  * Refund out         = SUM(return.refund_amount) where refund_method=X & status IN (APPROVED, COMPLETED)
  * Expense out        = SUM(expense.amount) where payment_method = X (CASH only reduces drawer)
  * Expected balance   = opening_balance + received - refunds - expenses
  * Cash change given  = SUM(payment.change_given) where method=CASH & status=CONFIRMED
    (subtracted inside 'received' for CASH; reported separately for transparency)

Everything is branch + session_date scoped (business day = session_date in
branch local timezone — using UTC day boundaries for Phase 1; Phase 4 will
introduce proper branch timezones).
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus, ReturnStatus
from app.models.expense import Expense
from app.models.payment import Payment, PaymentAllocation
from app.models.returns import Return


# Statuses that mean "this return moved money out".
_REFUND_STATUSES = (ReturnStatus.APPROVED, ReturnStatus.COMPLETED)


def _day_bounds(session_date: date) -> tuple[datetime, datetime]:
    """Return [start, end) UTC datetimes for a business day.

    Phase 1: assumes branch operates in UTC-aligned day boundaries.
    Phase 4 will switch to branch.timezone.
    """
    start = datetime.combine(session_date, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    return start, end


def _normalise_detail(detail: Optional[str]) -> tuple[str, Optional[str]]:
    """Return (detail_key, original_detail).

    detail_key is uppercase+trimmed, or "" for no detail.
    """
    if not detail:
        return "", None
    return detail.strip().upper(), detail.strip()


def summarise_channel(
    db: Session,
    *,
    organization_id: UUID,
    branch_id: UUID,
    session_date: date,
    method: str,
    detail_key: str,
    opening_balance: Decimal,
) -> dict:
    """Compute the full financial summary for one (method, detail) channel."""
    start, end = _day_bounds(session_date)

    # ---- 1. Payments received via this channel --------------------------
    # Join PaymentAllocation? No — Payment.amount is what the customer paid.
    # For CASH we subtract change (change came back out of drawer).
    payment_filter = [
        Payment.organization_id == organization_id,
        Payment.branch_id == branch_id,
        Payment.status == PaymentStatus.CONFIRMED,
        Payment.method == method,
        Payment.confirmed_at >= start,
        Payment.confirmed_at < end,
    ]
    # Detail filter: exact match on normalised detail
    if detail_key:
        # payment_method_detail may be stored in original form. Compare upper-trimmed.
        payment_filter.append(func.upper(func.trim(Payment.payment_method_detail)) == detail_key)
    else:
        payment_filter.append(
            (Payment.payment_method_detail.is_(None)) |
            (func.trim(Payment.payment_method_detail) == "")
        )

    payment_rows = db.execute(
        select(Payment.amount, Payment.change_given).where(*payment_filter)
    ).all()
    total_payment_amount = sum((Decimal(str(r[0])) for r in payment_rows), Decimal("0.00"))
    total_change_given = sum((Decimal(str(r[1] or 0)) for r in payment_rows), Decimal("0.00"))

    # Cash into drawer excludes change; M-Pesa/Card/Bank have zero change
    if method == PaymentMethod.CASH.value:
        total_received = total_payment_amount - total_change_given
    else:
        total_received = total_payment_amount

    # ---- 2. Refunds via this channel -----------------------------------
    # Return.refund_method is a PaymentMethod enum; detail isn't stored on
    # Return, so refunds reduce ALL detail buckets of the same method.
    # Phase 2 will add Return.refund_detail for exact Till/Pochi tracking.
    refund_rows = db.execute(
        select(func.coalesce(func.sum(Return.refund_amount), 0)).where(
            Return.organization_id == organization_id,
            Return.branch_id == branch_id,
            Return.refund_method == method,
            Return.status.in_(_REFUND_STATUSES),
            Return.created_at >= start,
            Return.created_at < end,
        )
    ).scalar() or 0
    total_refunds = Decimal(str(refund_rows))

    # ---- 3. Expenses paid via this channel -----------------------------
    # Expense.payment_method is String; only CASH draws down the physical
    # drawer. Non-cash expenses are recorded as accounting entries but
    # do not reduce a payment channel's drawer.
    if method == PaymentMethod.CASH.value:
        expense_rows = db.execute(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.organization_id == organization_id,
                Expense.branch_id == branch_id,
                Expense.expense_date == session_date,
                func.upper(func.trim(Expense.payment_method)) == "CASH",
            )
        ).scalar() or 0
        total_expenses = Decimal(str(expense_rows))
    else:
        total_expenses = Decimal("0.00")

    # ---- 4. Expected balance ------------------------------------------
    expected = (
        Decimal(str(opening_balance))
        + total_received
        - total_refunds
        - total_expenses
    )

    return {
        "method": method,
        "detail": None if detail_key == "" else detail_key,
        "detail_key": detail_key,
        "opening_balance": Decimal(str(opening_balance)),
        "total_received": total_received,
        "total_refunds": total_refunds,
        "total_expenses": total_expenses,
        "total_change_given": total_change_given,
        "expected_balance": expected,
    }