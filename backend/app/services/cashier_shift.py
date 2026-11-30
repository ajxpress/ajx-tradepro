"""
Business logic for cashier shifts.

A shift is a cashier's individual drawer during a specific DailySession.
Each cashier opens their own shift; multiple shifts can be open at once
(one per cashier) under the same session.

Key concept:
  expected_cash = opening_cash
                + cash_received
                - cash_refunds
                - cash_expenses
                + transfers_in - transfers_out
                + adjustments (signed)

where "cash_*" only counts movements attributed to THIS shift's orders,
and transfers are only counted when CONFIRMED.

Phase 4C state machine:
  OPEN
    ├─ close (variance == 0)  → CLOSED
    ├─ close (variance != 0)  → PENDING_APPROVAL
    └─ auto-close (midnight)  → CLOSED_AUTO_UNRECONCILED
         └─ manager reconcile
              ├─ variance == 0  → CLOSED
              └─ variance != 0  → PENDING_APPROVAL
  PENDING_APPROVAL
    └─ approve → CLOSED
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.cash_adjustment import CashAdjustment
from app.models.cashier_shift import CashierShift
from app.models.cashier_transfer import CashierTransfer
from app.models.daily_session import DailySession
from app.models.enums import OrderStatus, PaymentMethod, PaymentStatus
from app.models.expense import Expense
from app.models.order import Order
from app.models.payment import Payment, PaymentAllocation
from app.models.returns import Return
from app.services.branch_time import branch_today, day_bounds_utc


# ===========================================================================
# Expected cash computation
# ===========================================================================
def _expected_cash_for_shift(db: Session, shift: CashierShift) -> Decimal:
    """
    Compute what SHOULD be in the cashier's drawer right now.

    opening_cash
    + SUM(payment.amount - payment.change_given) for CONFIRMED CASH payments
      on orders attributed to this shift
    - SUM(refund_amount) for APPROVED/COMPLETED CASH refunds on this shift's orders
    - SUM(expense.amount) for CASH expenses recorded by THIS user during this session
    + SUM(transfer.amount) for CONFIRMED transfers INTO this shift
    - SUM(transfer.amount) for CONFIRMED transfers OUT of this shift
    + SUM(adjustment.amount) for adjustments recorded against this shift
      (amount is signed: negative for cash out, positive for cash in)
    """
    branch = db.get(Branch, shift.branch_id)
    if not branch:
        return shift.opening_cash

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

    # 4. CONFIRMED transfers — in (target) and out (source)
    transfers_in = db.execute(
        select(func.coalesce(func.sum(CashierTransfer.amount), 0)).where(
            CashierTransfer.organization_id == shift.organization_id,
            CashierTransfer.branch_id == shift.branch_id,
            CashierTransfer.target_shift_id == shift.id,
            CashierTransfer.status == "CONFIRMED",
        )
    ).scalar() or 0
    transfers_out = db.execute(
        select(func.coalesce(func.sum(CashierTransfer.amount), 0)).where(
            CashierTransfer.organization_id == shift.organization_id,
            CashierTransfer.branch_id == shift.branch_id,
            CashierTransfer.source_shift_id == shift.id,
            CashierTransfer.status == "CONFIRMED",
        )
    ).scalar() or 0

    # 5. Adjustments attributed to this shift (signed)
    adj_rows = db.execute(
        select(func.coalesce(func.sum(CashAdjustment.amount), 0)).where(
            CashAdjustment.organization_id == shift.organization_id,
            CashAdjustment.branch_id == shift.branch_id,
            CashAdjustment.shift_id == shift.id,
        )
    ).scalar() or 0

    return (
        shift.opening_cash
        + total_received
        - total_refunds
        - total_expenses
        + Decimal(str(transfers_in))
        - Decimal(str(transfers_out))
        + Decimal(str(adj_rows))
    )


# ===========================================================================
# Open / close
# ===========================================================================
def open_shift(
    db: Session,
    *,
    organization_id: UUID,
    branch_id: UUID,
    user_id: UUID,
    opening_cash: Decimal,
) -> CashierShift:
    """Open a new shift for a user. Raises ValueError on conflict."""
    branch = db.get(Branch, branch_id)
    if not branch:
        raise ValueError("Branch not found")

    today = branch_today(branch.timezone)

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
    """
    Close an open shift, computing expected/variance.

    NOTE: this function does NOT decide the final status
    (CLOSED vs PENDING_APPROVAL). That decision lives in the route layer's
    `_apply_close()` helper so it can be aware of verification_mode in a
    future patch. The caller MUST set `shift.status` after this returns.
    """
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
    # Caller sets final status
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


# ===========================================================================
# Auto-close (midnight scheduler)
# ===========================================================================
def close_all_open_shifts_for_stale_sessions(db: Session) -> int:
    """
    Called by the midnight scheduler. Closes any OPEN shift whose session
    is no longer today, marking it CLOSED_AUTO_UNRECONCILED so a manager
    must reconcile the missing actual_cash next morning.

    Returns count closed.
    """
    now_utc = datetime.now(timezone.utc)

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

        expected = _expected_cash_for_shift(db, shift)
        shift.expected_cash = expected
        shift.actual_cash = None
        shift.variance = None
        shift.closed_at = now_utc
        shift.auto_closed_at = now_utc
        shift.closed_by_user_id = None
        shift.close_type = "AUTO"
        shift.status = "CLOSED_AUTO_UNRECONCILED"
        shift.notes = (shift.notes or "") + "\nAuto-closed by system at end of business day."
        closed += 1

    return closed


# ===========================================================================
# Phase 4C: Transfers
# ===========================================================================
def create_transfer(
    db: Session,
    *,
    organization_id: UUID,
    branch_id: UUID,
    source_shift_id: UUID,
    target_shift_id: UUID,
    amount: Decimal,
    initiated_by_user_id: UUID,
    reason: Optional[str] = None,
) -> CashierTransfer:
    """
    Initiate a cash transfer. Creates in PENDING status; both shifts must
    belong to the same OPEN session. Does NOT move cash until confirmed.
    """
    if amount <= 0:
        raise ValueError("Transfer amount must be positive")
    if source_shift_id == target_shift_id:
        raise ValueError("Source and target shifts must be different")

    source = db.get(CashierShift, source_shift_id)
    target = db.get(CashierShift, target_shift_id)
    if not source or not target:
        raise ValueError("Shift not found")
    if source.organization_id != organization_id or target.organization_id != organization_id:
        raise ValueError("Shift not found")
    if source.branch_id != branch_id or target.branch_id != branch_id:
        raise ValueError("Both shifts must be in the same branch")
    if source.session_id != target.session_id:
        raise ValueError("Transfers require both shifts in the same session")
    if source.status != "OPEN" or target.status != "OPEN":
        raise ValueError("Both shifts must be OPEN")

    # Guard: cannot transfer more than what's in the source drawer
    current_source_cash = _expected_cash_for_shift(db, source)
    if amount > current_source_cash:
        raise ValueError(
            f"Transfer amount {amount} exceeds source drawer expected cash {current_source_cash}"
        )

    transfer = CashierTransfer(
        organization_id=organization_id,
        branch_id=branch_id,
        session_id=source.session_id,
        source_shift_id=source_shift_id,
        target_shift_id=target_shift_id,
        amount=amount,
        reason=reason,
        status="PENDING",
        initiated_by_user_id=initiated_by_user_id,
        initiated_at=datetime.now(timezone.utc),
    )
    db.add(transfer)
    db.flush()
    return transfer


def confirm_transfer(
    db: Session,
    *,
    transfer: CashierTransfer,
    confirmed_by_user_id: UUID,
) -> CashierTransfer:
    """Confirm a PENDING transfer. Cash moves now."""
    if transfer.status != "PENDING":
        raise ValueError(f"Transfer is {transfer.status}, not PENDING")

    transfer.status = "CONFIRMED"
    transfer.confirmed_by_user_id = confirmed_by_user_id
    transfer.confirmed_at = datetime.now(timezone.utc)
    return transfer


def cancel_transfer(
    db: Session,
    *,
    transfer: CashierTransfer,
    cancelled_by_user_id: UUID,
    cancel_reason: Optional[str] = None,
) -> CashierTransfer:
    """Cancel a PENDING transfer. No cash moves."""
    if transfer.status != "PENDING":
        raise ValueError(f"Transfer is {transfer.status}, not PENDING")

    transfer.status = "CANCELLED"
    transfer.cancelled_at = datetime.now(timezone.utc)
    if cancel_reason:
        transfer.cancel_reason = cancel_reason
    return transfer


# ===========================================================================
# Phase 4C: Cash adjustments
# ===========================================================================
def create_adjustment(
    db: Session,
    *,
    organization_id: UUID,
    branch_id: UUID,
    session_id: Optional[UUID],
    shift_id: Optional[UUID],
    adjustment_type: str,
    amount: Decimal,
    reason: str,
    recorded_by_user_id: UUID,
) -> CashAdjustment:
    """
    Record a signed cash adjustment (petty cash, deposit, owner draw, etc.).
    Amount must be non-zero. Sign convention: negative = cash out, positive = in.
    """
    if amount == 0:
        raise ValueError("Adjustment amount cannot be zero")
    if not reason or not reason.strip():
        raise ValueError("Adjustment reason is required")

    valid_types = {
        "PETTY_CASH",
        "BANK_DEPOSIT",
        "OWNER_DRAW",
        "CASH_INJECTION",
        "OTHER",
    }
    if adjustment_type not in valid_types:
        raise ValueError(f"Invalid adjustment_type: {adjustment_type}")

    # If a shift is specified, it must exist, be OPEN, and belong to the session
    if shift_id:
        shift = db.get(CashierShift, shift_id)
        if not shift:
            raise ValueError("Shift not found")
        if shift.organization_id != organization_id or shift.branch_id != branch_id:
            raise ValueError("Shift not found")
        if shift.status != "OPEN":
            raise ValueError("Adjustments can only be made to OPEN shifts")
        if session_id and shift.session_id != session_id:
            raise ValueError("Shift does not belong to the given session")

    adj = CashAdjustment(
        organization_id=organization_id,
        branch_id=branch_id,
        session_id=session_id,
        shift_id=shift_id,
        adjustment_type=adjustment_type,
        amount=amount,
        reason=reason.strip(),
        recorded_by_user_id=recorded_by_user_id,
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(adj)
    db.flush()
    return adj