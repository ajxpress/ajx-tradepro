
"""
Centralised financial calculations for a daily session.

Financial rules:
- CASH received = payment amount - change given.
- Non-cash received = payment amount.
- Refunds reduce only their matching refund method and detail.
- CASH expenses reduce the physical cash drawer.
- Expected balance = opening + received - refunds - expenses.
- All transaction timestamps use the branch's local business-day boundaries.

Business-day boundaries are converted to UTC before querying timestamp
columns, ensuring correct results for branches in different timezones.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.enums import (
    PaymentMethod,
    PaymentStatus,
    ReturnStatus,
)
from app.models.expense import Expense
from app.models.payment import Payment
from app.models.returns import Return


# Returns that represent money actually refunded.
_REFUND_STATUSES = (
    ReturnStatus.APPROVED,
    ReturnStatus.COMPLETED,
)

DEFAULT_BRANCH_TIMEZONE = "Africa/Nairobi"


def _normalise_detail(
    detail: Optional[str],
) -> tuple[str, Optional[str]]:
    """
    Return (detail_key, original_detail).

    detail_key is uppercase and trimmed.
    Empty or missing detail becomes "".
    """
    if not detail:
        return "", None

    cleaned = detail.strip()

    if not cleaned:
        return "", None

    return cleaned.upper(), cleaned


def _day_bounds(
    session_date: date,
    branch_timezone: str,
) -> tuple[datetime, datetime]:
    """
    Return UTC [start, end) boundaries for a branch-local business day.

    Both boundaries are independently calculated in the branch timezone
    before conversion to UTC. This also handles daylight-saving changes.
    """
    try:
        local_zone = ZoneInfo(
            branch_timezone or DEFAULT_BRANCH_TIMEZONE
        )
    except ZoneInfoNotFoundError:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Invalid branch timezone: {branch_timezone}. "
                "Please correct the branch timezone in settings."
            ),
        )

    local_start = datetime.combine(
        session_date,
        time.min,
        tzinfo=local_zone,
    )

    local_end = datetime.combine(
        session_date + timedelta(days=1),
        time.min,
        tzinfo=local_zone,
    )

    return (
        local_start.astimezone(timezone.utc),
        local_end.astimezone(timezone.utc),
    )


def _get_branch_timezone(
    db: Session,
    organization_id: UUID,
    branch_id: UUID,
) -> str:
    """Get the timezone configured for the requested organization branch."""

    branch_timezone = db.execute(
        select(Branch.timezone).where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
        )
    ).scalar_one_or_none()

    if branch_timezone is None:
        # A branch with no configured timezone uses the Kenyan default.
        branch_exists = db.execute(
            select(Branch.id).where(
                Branch.id == branch_id,
                Branch.organization_id == organization_id,
            )
        ).scalar_one_or_none()

        if branch_exists is None:
            raise HTTPException(
                status_code=404,
                detail="Branch not found",
            )

        return DEFAULT_BRANCH_TIMEZONE

    return branch_timezone or DEFAULT_BRANCH_TIMEZONE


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
    """
    Calculate the financial summary for one payment channel.

    A channel is identified by:
        organization + branch + session date + method + detail.

    Examples:
        CASH
        MPESA / TILL 4117234
        MPESA / PAYBILL 123456
        MPESA / POCHI

    Refunds are matched to their specific destination detail.
    """

    # ---------------------------------------------------------
    # 1. Resolve branch-local business-day boundaries.
    # ---------------------------------------------------------
    branch_timezone = _get_branch_timezone(
        db,
        organization_id,
        branch_id,
    )

    start, end = _day_bounds(
        session_date,
        branch_timezone,
    )

    method_value = (
        method.value
        if isinstance(method, PaymentMethod)
        else str(method)
    )

    normalized_detail, _ = _normalise_detail(detail_key)

    # ---------------------------------------------------------
    # 2. Payments received through this channel.
    # ---------------------------------------------------------
    payment_filter = [
        Payment.organization_id == organization_id,
        Payment.branch_id == branch_id,
        Payment.status == PaymentStatus.CONFIRMED,
        Payment.method == method_value,
        Payment.confirmed_at >= start,
        Payment.confirmed_at < end,
    ]

    if normalized_detail:
        payment_filter.append(
            func.upper(
                func.trim(Payment.payment_method_detail)
            ) == normalized_detail
        )
    else:
        payment_filter.append(
            (
                Payment.payment_method_detail.is_(None)
            )
            | (
                func.trim(Payment.payment_method_detail) == ""
            )
        )

    payment_rows = db.execute(
        select(
            Payment.amount,
            Payment.change_given,
        ).where(*payment_filter)
    ).all()

    total_payment_amount = sum(
        (
            Decimal(str(row[0] or 0))
            for row in payment_rows
        ),
        Decimal("0.00"),
    )

    total_change_given = sum(
        (
            Decimal(str(row[1] or 0))
            for row in payment_rows
        ),
        Decimal("0.00"),
    )

    # Physical cash received excludes change returned to customers.
    if method_value == PaymentMethod.CASH.value:
        total_received = (
            total_payment_amount - total_change_given
        )
    else:
        total_received = total_payment_amount

    # ---------------------------------------------------------
    # 3. Refunds through this channel.
    #
    # IMPORTANT:
    # A refund is deducted only from its matching detail bucket.
    # A refund with no detail is assigned only to the blank-detail
    # bucket. It is never deducted from every detailed channel.
    # ---------------------------------------------------------
    refund_filter = [
        Return.organization_id == organization_id,
        Return.branch_id == branch_id,
        Return.refund_method == method_value,
        Return.status.in_(_REFUND_STATUSES),
        Return.created_at >= start,
        Return.created_at < end,
    ]

    if normalized_detail:
        refund_filter.append(
            func.upper(
                func.trim(Return.refund_method_detail)
            ) == normalized_detail
        )
    else:
        refund_filter.append(
            (
                Return.refund_method_detail.is_(None)
            )
            | (
                func.trim(Return.refund_method_detail) == ""
            )
        )

    refund_total = db.execute(
        select(
            func.coalesce(
                func.sum(Return.refund_amount),
                0,
            )
        ).where(*refund_filter)
    ).scalar() or 0

    total_refunds = Decimal(str(refund_total))

    # ---------------------------------------------------------
    # 4. Expenses.
    #
    # Only CASH expenses reduce the physical cash drawer.
    # Expense.expense_date is already a branch-local date.
    # ---------------------------------------------------------
    if method_value == PaymentMethod.CASH.value:
        expense_total = db.execute(
            select(
                func.coalesce(
                    func.sum(Expense.amount),
                    0,
                )
            ).where(
                Expense.organization_id == organization_id,
                Expense.branch_id == branch_id,
                Expense.expense_date == session_date,
                func.upper(
                    func.trim(Expense.payment_method)
                ) == PaymentMethod.CASH.value,
            )
        ).scalar() or 0

        total_expenses = Decimal(str(expense_total))
    else:
        total_expenses = Decimal("0.00")

    # ---------------------------------------------------------
    # 5. Expected closing balance.
    # ---------------------------------------------------------
    opening = Decimal(str(opening_balance or 0))

    expected = (
        opening
        + total_received
        - total_refunds
        - total_expenses
    )

    # ---------------------------------------------------------
    # 6. Return summary.
    # ---------------------------------------------------------
    return {
        "method": method_value,
        "detail": normalized_detail or None,
        "detail_key": normalized_detail,
        "opening_balance": opening,
        "total_received": total_received,
        "total_refunds": total_refunds,
        "total_expenses": total_expenses,
        "total_change_given": total_change_given,
        "expected_balance": expected,
    }
