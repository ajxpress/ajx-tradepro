from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.daily_session import DailySession
from app.models.enums import PaymentMethod, Role
from app.models.session_payment_channel import SessionPaymentChannel
from app.models.user import User
from app.schemas.daily_session import (
    ChannelSummary,
    CloseSessionRequest,
    DailySessionResponse,
    LiveSessionSummaryResponse,
    OpenSessionRequest,
    OpeningBalanceEntry,
    ClosingBalanceEntry,
)
from app.services.session_finance import _normalise_detail, summarise_channel
from app.services.branch_payment_channels import get_enabled_channels

router = APIRouter(prefix="/daily-sessions", tags=["daily_sessions"])

_ALLOWED_OPEN = {Role.OWNER, Role.MANAGER, Role.CASHIER}
_ALLOWED_CLOSE = {Role.OWNER, Role.MANAGER, Role.CASHIER}
_ALLOWED_VIEW = {Role.OWNER, Role.MANAGER, Role.ACCOUNTANT, Role.CASHIER}


def _assert_branch_access(current_user: User, branch: Branch) -> None:
    """Non-owner roles may only operate on their own branch."""
    if current_user.role in (Role.OWNER,):
        return
    user_branch = getattr(current_user, "branch_id", None)
    if user_branch is not None and user_branch != branch.id:
        raise HTTPException(status_code=403, detail="You can only operate on your own branch")


def _ensure_channel_row(
    db: Session,
    *,
    session: DailySession,
    method: str,
    detail: Optional[str],
    opening_balance: Decimal,
) -> SessionPaymentChannel:
    """Idempotently create or return a channel row for this session."""
    detail_key, detail_clean = _normalise_detail(detail)
    existing = db.execute(
        select(SessionPaymentChannel).where(
            SessionPaymentChannel.session_id == session.id,
            SessionPaymentChannel.method == method,
            SessionPaymentChannel.detail_key == detail_key,
        )
    ).scalar_one_or_none()
    if existing:
        return existing
    row = SessionPaymentChannel(
        organization_id=session.organization_id,
        session_id=session.id,
        method=method,
        detail_key=detail_key,
        detail=detail_clean,
        opening_balance=opening_balance,
    )
    db.add(row)
    return row


@router.post("/open", response_model=DailySessionResponse, status_code=status.HTTP_201_CREATED)
def open_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: OpenSessionRequest,
) -> DailySessionResponse:
    if current_user.role not in _ALLOWED_OPEN:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    today = date.today()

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

    # Determine the opening balances to use.
    # Priority: explicit 'channels' > 'opening_cash' > 'zero default from config'.
    opening_entries: list[OpeningBalanceEntry] = []
    
    if payload.channels:
        # De-dupe on (method, detail_key), keep last
        seen: dict[tuple[str, str], OpeningBalanceEntry] = {}
        for entry in payload.channels:
            key = (entry.method, _normalise_detail(entry.detail)[0])
            seen[key] = entry
        opening_entries = list(seen.values())
    elif payload.opening_cash is not None:
        opening_entries = [
            OpeningBalanceEntry(
                method=PaymentMethod.CASH.value,
                detail=None,
                opening_balance=payload.opening_cash,
            )
        ]
    elif payload.open_with_zero_balances:
        # NEW: Read the branch config to generate 0-balance entries for all enabled channels
        configured = get_enabled_channels(branch)
        opening_entries = [
            OpeningBalanceEntry(
                method=c["method"],
                detail=c["detail"],
                opening_balance=Decimal("0.00"),
            ) for c in configured
        ]
        # Fallback if branch has no config
        if not opening_entries:
            opening_entries = [
                OpeningBalanceEntry(
                    method=PaymentMethod.CASH.value,
                    detail=None,
                    opening_balance=Decimal("0.00"),
                )
            ]

    session = DailySession(
        organization_id=current_user.organization_id,
        branch_id=payload.branch_id,
        session_date=today,
        status="OPEN",
        # Mirror CASH opening into legacy field
        opening_cash=next(
            (e.opening_balance for e in opening_entries
             if e.method == PaymentMethod.CASH.value and not e.detail),
            Decimal("0.00"),
        ),
        opened_by_user_id=current_user.id,
        opened_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.flush()  # get session.id

    for entry in opening_entries:
        _ensure_channel_row(
            db,
            session=session,
            method=entry.method,
            detail=entry.detail,
            opening_balance=entry.opening_balance,
        )

    db.commit()
    db.refresh(session)
    return session


@router.get("/current", response_model=Optional[DailySessionResponse])
def get_current_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: Optional[UUID] = None,
) -> Optional[DailySessionResponse]:
    """Return the OPEN session for the caller's branch today, or null."""
    if current_user.role not in _ALLOWED_VIEW:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    target_branch = branch_id or getattr(current_user, "branch_id", None)
    if target_branch is None:
        # Owners / accountants may query branch=... ; require it explicitly
        raise HTTPException(status_code=400, detail="branch_id is required")

    branch = db.get(Branch, target_branch)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")
    _assert_branch_access(current_user, branch)

    session = db.execute(
        select(DailySession).where(
            DailySession.organization_id == current_user.organization_id,
            DailySession.branch_id == target_branch,
            DailySession.session_date == date.today(),
            DailySession.status == "OPEN",
        )
    ).scalar_one_or_none()
    return session


@router.get("/{session_id}/live-summary", response_model=LiveSessionSummaryResponse)
def live_summary(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: UUID,
) -> LiveSessionSummaryResponse:
    if current_user.role not in _ALLOWED_VIEW:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    session = db.execute(
        select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    channel_rows = db.execute(
        select(SessionPaymentChannel)
        .where(SessionPaymentChannel.session_id == session.id)
        .order_by(SessionPaymentChannel.method, SessionPaymentChannel.detail_key)
    ).scalars().all()

    summaries: list[ChannelSummary] = []
    for ch in channel_rows:
        s = summarise_channel(
            db,
            organization_id=session.organization_id,
            branch_id=session.branch_id,
            session_date=session.session_date,
            method=ch.method,
            detail_key=ch.detail_key,
            opening_balance=ch.opening_balance,
        )
        s["actual_balance"] = ch.actual_balance
        s["variance"] = ch.variance
        summaries.append(ChannelSummary(**s))

    return LiveSessionSummaryResponse(
        session_id=session.id,
        session_date=session.session_date,
        status=session.status,
        channel_summaries=summaries,
    )


@router.post("/{session_id}/close", response_model=DailySessionResponse)
def close_session(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: UUID,
    payload: CloseSessionRequest,
) -> DailySessionResponse:
    if current_user.role not in _ALLOWED_CLOSE:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    session = db.execute(
        select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "OPEN":
        raise HTTPException(status_code=400, detail=f"Session is {session.status}, cannot close")

    # Build the map of actual-counts to apply.
    actuals: dict[tuple[str, str], Decimal] = {}
    if payload.closing_channels:
        for entry in payload.closing_channels:
            dk, _ = _normalise_detail(entry.detail)
            actuals[(entry.method, dk)] = entry.actual_balance
    elif payload.actual_cash is not None:
        actuals[(PaymentMethod.CASH.value, "")] = payload.actual_cash

    # Load (or lazily create) channel rows.
    channel_rows = db.execute(
        select(SessionPaymentChannel).where(SessionPaymentChannel.session_id == session.id)
    ).scalars().all()
    if not channel_rows:
        # Session opened before this upgrade — create the CASH row from legacy field.
        channel_rows = [
            _ensure_channel_row(
                db,
                session=session,
                method=PaymentMethod.CASH.value,
                detail=None,
                opening_balance=session.opening_cash,
            )
        ]

    now = datetime.now(timezone.utc)
    legacy_cash_expected: Optional[Decimal] = None
    legacy_cash_actual: Optional[Decimal] = None
    legacy_cash_variance: Optional[Decimal] = None

    for ch in channel_rows:
        summary = summarise_channel(
            db,
            organization_id=session.organization_id,
            branch_id=session.branch_id,
            session_date=session.session_date,
            method=ch.method,
            detail_key=ch.detail_key,
            opening_balance=ch.opening_balance,
        )
        expected = summary["expected_balance"]
        actual = actuals.get((ch.method, ch.detail_key))
        if actual is None:
            actual = None
            variance = None
        else:
            variance = actual - expected

        ch.expected_balance = expected
        ch.actual_balance = actual
        ch.variance = variance
        ch.closed_at = now
        ch.computed_at = now

        if ch.method == PaymentMethod.CASH.value and ch.detail_key == "":
            legacy_cash_expected = expected
            legacy_cash_actual = actual
            legacy_cash_variance = variance

    # Mirror into legacy fields for old reports.
    if legacy_cash_expected is not None:
        session.expected_cash = legacy_cash_expected
        session.actual_cash = legacy_cash_actual
        session.variance = legacy_cash_variance

    session.closed_by_user_id = current_user.id
    session.closed_at = now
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
    if current_user.role not in _ALLOWED_VIEW:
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