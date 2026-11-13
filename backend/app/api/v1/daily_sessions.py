from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.daily_session import DailySession
from app.models.enums import OrderStatus, PaymentMethod, Role
from app.models.expense import Expense
from app.models.order import Order
from app.models.user import User
from app.schemas.daily_session import (
    CloseSessionRequest,
    DailySessionResponse,
    OpenSessionRequest,
)

router = APIRouter(prefix="/daily-sessions", tags=["daily_sessions"])


@router.post("/open", response_model=DailySessionResponse, status_code=status.HTTP_201_CREATED)
def open_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: OpenSessionRequest,
) -> DailySessionResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    today = date.today()

    # Check if a session is already open for this branch today
    existing = db.execute(
        select(DailySession).where(
            DailySession.organization_id == current_user.organization_id,
            DailySession.branch_id == payload.branch_id,
            DailySession.session_date == today,
            DailySession.status == "OPEN",
        )
    ).scalar_one_or_none()

    if existing:
        raise HTTPException(status_code=400, detail="A session is already open for this branch today.")

    session = DailySession(
        organization_id=current_user.organization_id,
        branch_id=payload.branch_id,
        session_date=today,
        status="OPEN",
        opening_cash=payload.opening_cash,
        opened_by_user_id=current_user.id,
        opened_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.post("/{session_id}/close", response_model=DailySessionResponse)
def close_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: UUID,
    payload: CloseSessionRequest,
) -> DailySessionResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    session = db.execute(
        select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status != "OPEN":
        raise HTTPException(status_code=400, detail="Session is already closed")

    # 1. Calculate Cash Sales for this session's date
    # We only count orders paid in CASH
    cash_sales = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.organization_id == current_user.organization_id,
                Order.branch_id == session.branch_id,
                Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
                Order.payment_confirmed_at >= datetime.combine(
                    session.session_date, time.min, tzinfo=timezone.utc
                ),
                Order.payment_confirmed_at < datetime.combine(
                    session.session_date + timedelta(days=1), time.min, tzinfo=timezone.utc
                ),
            )
        ).scalar() or 0
    )

    # 2. Calculate Cash Expenses for this session's date
    cash_expenses = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(
                Expense.organization_id == current_user.organization_id,
                Expense.branch_id == session.branch_id,
                Expense.expense_date == session.session_date,
                Expense.payment_method == "CASH",
            )
        ).scalar() or 0
    )

    # 3. Calculate Expected Cash
    # Opening + Cash Sales - Cash Expenses
    expected = session.opening_cash + cash_sales - cash_expenses

    # 4. Calculate Variance
    variance = payload.actual_cash - expected

    session.expected_cash = expected
    session.actual_cash = payload.actual_cash
    session.variance = variance
    session.closed_by_user_id = current_user.id
    session.closed_at = datetime.now(timezone.utc)
    session.notes = payload.notes
    session.status = "CLOSED"

    db.commit()
    db.refresh(session)
    return session


@router.get("", response_model=list[DailySessionResponse])
def list_sessions(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> list[DailySessionResponse]:
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    stmt = (
        select(DailySession)
        .where(DailySession.organization_id == current_user.organization_id)
        .order_by(DailySession.session_date.desc())
    )
    return db.execute(stmt).scalars().all()


@router.get("/{session_id}", response_model=DailySessionResponse)
def get_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: UUID,
) -> DailySessionResponse:
    session = db.execute(
        select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session