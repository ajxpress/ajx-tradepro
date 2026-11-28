"""
Business logic for cashier shifts.

A shift is a cashier's individual drawer during a specific DailySession.
Each cashier opens their own shift; multiple shifts can be open at once
(one per cashier) under the same session.

Key concept:
  expected_cash = opening_cash + cash_received - cash_refunds - cash_expenses
where "cash_*" only counts movements attributed to THIS shift's orders.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.cashier_shift import CashierShift
from app.models.daily_session import DailySession
from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus
from app.models.expense import Expense
from app.models.order import Order
from app.models.payment import Payment, PaymentAllocation
from app.models.returns import Return
from app.services.branch_time import branch_today, day_bounds_utc


def _expected_cash_for_shift(db: Session, shift: CashierShift) -> Decimal:
    """
    Compute what SHOULD be in the cashier's drawer right now.

    opening_cash
    + SUM(payment.amount - payment.change_given) for CONFIRMED CASH payments
      on orders attributed to this shift
    - SUM(refund_amount) for APPROVED/COMPLETED CASH refunds on this shift's orders
    - SUM(expense.amount) for CASH expenses recorded by THIS user during this session
    """
    branch = db.get(Branch, shift.branch_id)
    if not branch:
        return shift.opening_cash

    # Business day bounds for the shift's session
    session = db.get(DailySession, shift.session_id)
    if not session:
        return shift.opening_cash

    start_utc, end_utc = day_bounds_utc(branch.timezone, session.session_date)

    # 1. Cash received via orders attributed to this shift
    paid_rows = db.execute(
        select(Payment.amount, Payment.change_given)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(Order, Order.id == PaymentAllocation.order_id)
        .where(
            Payment.organization_id == shift.organization_id,
            Payment.branch_id == shift.branch_id,
            Payment.method == PaymentMethod.CASH,
            Payment.status == PaymentStatus.CONFIRMED,
            Payment.confirmed_at >= start_utc,
            Payment.confirmed_at < end_utc,
            Order.cashier_shift_id == shift.id,
        )
    ).all()

    total_received = sum(
        (Decimal(str(r[0])) - Decimal(str(r[1] or 0)) for r in paid_rows),
        Decimal("0.00"),
    )

    # 2. Cash refunds on this shift's orders
    refund_rows = db.execute(
        select(func.coalesce(func.sum(Return.refund_amount), 0))
        .join(Order, Order.id == Return.order_id)
        .where(
            Return.organization_id == shift.organization_id,
            Return.branch_id == shift.branch_id,
            Return.refund_method == PaymentMethod.CASH,
            Return.status.in_(["APPROVED", "COMPLETED"]),
            Return.created_at >= start_utc,
            Return.created_at < end_utc,
            Order.cashier_shift_id == shift.id,
        )
    ).scalar() or 0
    total_refunds = Decimal(str(refund_rows))

    # 3. Cash expenses recorded by THIS cashier during this session
    expense_rows = db.execute(
        select(func.coalesce(func.sum(Expense.amount), 0)).where(
            Expense.organization_id == shift.organization_id,
            Expense.branch_id == shift.branch_id,
            Expense.expense_date == session.session_date,
            func.upper(func.trim(Expense.payment_method)) == "CASH",
            Expense.recorded_by_user_id == shift.user_id,
        )
    ).scalar() or 0
    total_expenses = Decimal(str(expense_rows))

    return shift.opening_cash + total_received - total_refunds - total_expenses


def open_shift(
    db: Session,
    *,
    organization_id: UUID,
    branch_id: UUID,
    user_id: UUID,
    opening_cash: Decimal,
) -> CashierShift:
    """
    Open a new shift for a user. Returns the shift.
    Raises ValueError on conflict (no session open, duplicate shift, etc.).
    """
    branch = db.get(Branch, branch_id)
    if not branch:
        raise ValueError("Branch not found")

    today = branch_today(branch.timezone)

    # Find the currently OPEN session
    session = db.execute(
        select(DailySession).where(
            DailySession.organization_id == organization_id,
            DailySession.branch_id == branch_id,
            DailySession.session_date == today,
            DailySession.status == "OPEN",
        )
    ).scalar_one_or_none()
    if not session:
        raise ValueError("No open Daily Session. Open a session first.")

    # Check for existing OPEN shift for this user today
    existing = db.execute(
        select(CashierShift).where(
            CashierShift.organization_id == organization_id,
            CashierShift.branch_id == branch_id,
            CashierShift.session_id == session.id,
            CashierShift.user_id == user_id,
            CashierShift.status == "OPEN",
        )
    ).scalar_one_or_none()
    if existing:
        raise ValueError("You already have an open shift for this session.")

    shift = CashierShift(
        organization_id=organization_id,
        branch_id=branch_id,
        session_id=session.id,
        user_id=user_id,
        status="OPEN",
        opening_cash=opening_cash,
        opened_at=datetime.now(timezone.utc),
    )
    db.add(shift)
    db.flush()
    return shift


def close_shift(
    db: Session,
    *,
    shift: CashierShift,
    actual_cash: Decimal,
    closed_by_user_id: UUID,
    notes: Optional[str] = None,
    close_type: str = "MANUAL",
) -> CashierShift:
    """Close an open shift, computing expected/variance."""
    expected = _expected_cash_for_shift(db, shift)
    variance = actual_cash - expected

    now = datetime.now(timezone.utc)
    shift.expected_cash = expected
    shift.actual_cash = actual_cash
    shift.variance = variance
    shift.closed_at = now
    shift.closed_by_user_id = closed_by_user_id
    shift.close_type = close_type
    if close_type == "AUTO":
        shift.auto_closed_at = now
    if notes:
        shift.notes = notes
    shift.status = "CLOSED"
    return shift


def get_current_shift(
    db: Session, *, user_id: UUID, branch_id: UUID
) -> Optional[CashierShift]:
    """Return the user's OPEN shift for the current session, if any."""
    branch = db.get(Branch, branch_id)
    if not branch:
        return None
    today = branch_today(branch.timezone)

    return db.execute(
        select(CashierShift)
        .join(DailySession, DailySession.id == CashierShift.session_id)
        .where(
            CashierShift.branch_id == branch_id,
            CashierShift.user_id == user_id,
            CashierShift.status == "OPEN",
            DailySession.session_date == today,
            DailySession.status == "OPEN",
        )
    ).scalar_one_or_none()


def get_shift_expected_cash(db: Session, shift: CashierShift) -> Decimal:
    """Public helper — compute expected cash without closing."""
    return _expected_cash_for_shift(db, shift)


def close_all_open_shifts_for_stale_sessions(db: Session) -> int:
    """
    Called by the midnight scheduler. Closes any OPEN shift whose
    session is no longer today. Returns count closed.
    """
    from datetime import datetime, timezone as tz
    now_utc = datetime.now(tz.utc)

    open_shifts = db.execute(
        select(CashierShift).where(CashierShift.status == "OPEN")
    ).scalars().all()

    closed = 0
    for shift in open_shifts:
        session = db.get(DailySession, shift.session_id)
        if not session:
            continue
        branch = db.get(Branch, shift.branch_id)
        if not branch:
            continue
        today = branch_today(branch.timezone)
        if session.session_date >= today:
            continue

        # Compute expected and close
        expected = _expected_cash_for_shift(db, shift)
        shift.expected_cash = expected
        shift.actual_cash = None
        shift.variance = None
        shift.closed_at = now_utc
        shift.auto_closed_at = now_utc
        shift.closed_by_user_id = None
        shift.close_type = "AUTO"
        shift.status = "CLOSED"
        shift.notes = (shift.notes or "") + "\nAuto-closed by system at end of business day."
        closed += 1

    return closed