
from datetime import datetime, timezone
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
)
from app.services.branch_payment_channels import get_enabled_channels
from app.services.branch_time import branch_today
from app.services.session_finance import (
    _normalise_detail,
    summarise_channel,
)

router = APIRouter(prefix="/daily-sessions", tags=["daily_sessions"])


# Money-entry permissions are intentionally restricted.
# CASHIER and ACCOUNTANT can view sessions but cannot enter balances.
_ALLOWED_OPEN = {Role.OWNER, Role.MANAGER}
_ALLOWED_CLOSE = {Role.OWNER, Role.MANAGER}
_ALLOWED_RESUME = {Role.OWNER, Role.MANAGER}
_ALLOWED_VIEW = {
    Role.OWNER,
    Role.MANAGER,
    Role.ACCOUNTANT,
    Role.CASHIER,
}


def _require_role(current_user: User, allowed_roles: set[Role]) -> None:
    if current_user.role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )


def _assert_branch_access(current_user: User, branch: Branch) -> None:
    if branch.organization_id != current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found.",
        )

    if current_user.role == Role.OWNER:
        return

    user_branch_id = getattr(current_user, "branch_id", None)

    if user_branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not assigned to a branch.",
        )

    if user_branch_id != branch.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this branch.",
        )


def _method_value(method) -> str:
    value = method.value if isinstance(method, PaymentMethod) else str(method)
    value = value.strip().upper()

    if not value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Payment method cannot be empty.",
        )

    return value


def _channel_key(method, detail: Optional[str]) -> tuple[str, str]:
    return _method_value(method), _normalise_detail(detail)[0]


def _get_session_and_branch(
    db: Session,
    session_id: UUID,
    current_user: User,
    for_update: bool = False,
):
    stmt = select(DailySession).where(
        DailySession.id == session_id,
        DailySession.organization_id == current_user.organization_id,
    )

    if for_update:
        stmt = stmt.with_for_update()

    session = db.execute(stmt).scalar_one_or_none()

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Daily session not found.",
        )

    branch = db.execute(
        select(Branch).where(
            Branch.id == session.branch_id,
            Branch.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found.",
        )

    _assert_branch_access(current_user, branch)

    return session, branch


def _ensure_channel_row(
    db: Session,
    session: DailySession,
    method: str,
    detail: Optional[str],
    opening_balance: Decimal,
) -> SessionPaymentChannel:
    method_value = _method_value(method)
    detail_key, detail_clean = _normalise_detail(detail)

    existing = db.execute(
        select(SessionPaymentChannel).where(
            SessionPaymentChannel.organization_id == session.organization_id,
            SessionPaymentChannel.session_id == session.id,
            SessionPaymentChannel.method == method_value,
            SessionPaymentChannel.detail_key == detail_key,
        )
    ).scalar_one_or_none()

    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate opening channel: {method_value} {detail_key}".strip(),
        )

    row = SessionPaymentChannel(
        organization_id=session.organization_id,
        session_id=session.id,
        method=method_value,
        detail_key=detail_key,
        detail=detail_clean,
        opening_balance=opening_balance,
    )

    db.add(row)
    return row


def _configured_channel_values(channel) -> tuple[str, Optional[str]]:
    """
    Supports the dictionary/object channel configurations returned by
    branch payment-channel settings.
    """
    if isinstance(channel, dict):
        method = channel.get("method")
        detail = channel.get("detail")
    else:
        method = getattr(channel, "method", None)
        detail = getattr(channel, "detail", None)

    if method is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A configured payment channel has no payment method.",
        )

    return _method_value(method), detail


def _get_session_channels(db: Session, session_id: UUID):
    return db.execute(
        select(SessionPaymentChannel)
        .where(SessionPaymentChannel.session_id == session_id)
        .order_by(
            SessionPaymentChannel.method,
            SessionPaymentChannel.detail_key,
        )
    ).scalars().all()


# ---------------------------------------------------------------------------
# OPEN SESSION
# ---------------------------------------------------------------------------

@router.post(
    "/open",
    response_model=DailySessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def open_session(
    payload: OpenSessionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_OPEN)

    # Lock the branch first. This serializes concurrent attempts to open
    # a session for the same branch.
    branch = db.execute(
        select(Branch)
        .where(
            Branch.id == payload.branch_id,
            Branch.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found.",
        )

    _assert_branch_access(current_user, branch)

    today = branch_today(branch.timezone)

    existing_sessions = db.execute(
        select(DailySession).where(
            DailySession.organization_id == current_user.organization_id,
            DailySession.branch_id == branch.id,
            DailySession.session_date == today,
            DailySession.status == "OPEN",
        )
    ).scalars().all()

    if existing_sessions:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A session is already open for this branch today.",
        )

    opening_entries = []

    if payload.channels is not None:
        if not payload.channels:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide at least one opening channel.",
            )

        seen_keys = set()

        for entry in payload.channels:
            method = _method_value(entry.method)
            detail_key, detail_clean = _normalise_detail(entry.detail)
            key = (method, detail_key)

            if key in seen_keys:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Duplicate opening channel: {method} {detail_key}".strip(),
                )

            seen_keys.add(key)

            opening_entries.append(
                {
                    "method": method,
                    "detail": detail_clean,
                    "detail_key": detail_key,
                    "opening_balance": Decimal(str(entry.opening_balance)),
                }
            )

    elif payload.opening_cash is not None:
        opening_entries.append(
            {
                "method": PaymentMethod.CASH.value,
                "detail": None,
                "detail_key": "",
                "opening_balance": Decimal(str(payload.opening_cash)),
            }
        )

    elif payload.open_with_zero_balances:
        enabled_channels = get_enabled_channels(branch)

        seen_keys = set()

        for channel in enabled_channels:
            method, detail = _configured_channel_values(channel)
            detail_key, detail_clean = _normalise_detail(detail)
            key = (method, detail_key)

            if key in seen_keys:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Duplicate configured payment channel: {method} {detail_key}".strip(),
                )

            seen_keys.add(key)

            opening_entries.append(
                {
                    "method": method,
                    "detail": detail_clean,
                    "detail_key": detail_key,
                    "opening_balance": Decimal("0.00"),
                }
            )

        # A branch with no enabled channels still gets a cash drawer.
        if not opening_entries:
            opening_entries.append(
                {
                    "method": PaymentMethod.CASH.value,
                    "detail": None,
                    "detail_key": "",
                    "opening_balance": Decimal("0.00"),
                }
            )

    else:
        # Normally prevented by the request schema, retained defensively.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide opening channels, opening_cash, or enable zero balances.",
        )

    cash_opening = next(
        (
            entry["opening_balance"]
            for entry in opening_entries
            if entry["method"] == PaymentMethod.CASH.value
            and entry["detail_key"] == ""
        ),
        Decimal("0.00"),
    )

    session = DailySession(
        organization_id=current_user.organization_id,
        branch_id=branch.id,
        session_date=today,
        status="OPEN",
        close_type="MANUAL",
        opening_cash=cash_opening,
        opened_by_user_id=current_user.id,
        opened_at=datetime.now(timezone.utc),
    )

    db.add(session)
    db.flush()

    for entry in opening_entries:
        _ensure_channel_row(
            db=db,
            session=session,
            method=entry["method"],
            detail=entry["detail"],
            opening_balance=entry["opening_balance"],
        )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(session)
    return session


# ---------------------------------------------------------------------------
# CURRENT OPEN SESSION
# ---------------------------------------------------------------------------

@router.get(
    "/current",
    response_model=Optional[DailySessionResponse],
)
def get_current_session(
    branch_id: Optional[UUID] = None,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_VIEW)

    target_branch_id = branch_id or current_user.branch_id

    if target_branch_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="branch_id is required.",
        )

    branch = db.execute(
        select(Branch).where(
            Branch.id == target_branch_id,
            Branch.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found.",
        )

    _assert_branch_access(current_user, branch)

    today = branch_today(branch.timezone)

    sessions = db.execute(
        select(DailySession).where(
            DailySession.organization_id == current_user.organization_id,
            DailySession.branch_id == branch.id,
            DailySession.session_date == today,
            DailySession.status == "OPEN",
        )
    ).scalars().all()

    if len(sessions) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple open sessions exist for this branch today. Please contact an administrator.",
        )

    return sessions[0] if sessions else None


# ---------------------------------------------------------------------------
# LIVE SESSION SUMMARY
# ---------------------------------------------------------------------------

@router.get(
    "/{session_id}/live-summary",
    response_model=LiveSessionSummaryResponse,
)
def get_live_session_summary(
    session_id: UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_VIEW)

    session, branch = _get_session_and_branch(
        db,
        session_id,
        current_user,
    )

    channels = _get_session_channels(db, session.id)
    summaries = []

    for channel in channels:
        summary = summarise_channel(
            db,
            organization_id=session.organization_id,
            branch_id=session.branch_id,
            session_date=session.session_date,
            method=channel.method,
            detail_key=channel.detail_key,
            opening_balance=channel.opening_balance,
        )

        summary["actual_balance"] = channel.actual_balance
        summary["variance"] = channel.variance

        summaries.append(ChannelSummary(**summary))

    return LiveSessionSummaryResponse(
        session_id=session.id,
        session_date=session.session_date,
        status=session.status,
        channel_summaries=summaries,
    )


# ---------------------------------------------------------------------------
# CLOSE SESSION
# ---------------------------------------------------------------------------

@router.post(
    "/{session_id}/close",
    response_model=DailySessionResponse,
)
def close_session(
    session_id: UUID,
    payload: CloseSessionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_CLOSE)

    session, branch = _get_session_and_branch(
        db,
        session_id,
        current_user,
        for_update=True,
    )

    if session.status != "OPEN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This session is not open.",
        )

    channels = _get_session_channels(db, session.id)

    # Backward compatibility for historical/legacy cash-only sessions.
    if not channels:
        _ensure_channel_row(
            db=db,
            session=session,
            method=PaymentMethod.CASH.value,
            detail=None,
            opening_balance=Decimal(str(session.opening_cash or 0)),
        )
        db.flush()
        channels = _get_session_channels(db, session.id)

    actuals = {}

    if payload.closing_channels is not None:
        if not payload.closing_channels:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Provide at least one closing channel count.",
            )

        for entry in payload.closing_channels:
            key = _channel_key(entry.method, entry.detail)

            if key in actuals:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Duplicate closing channel: {key[0]} {key[1]}".strip(),
                )

            actuals[key] = Decimal(str(entry.actual_balance))

    elif payload.actual_cash is not None:
        # Legacy clients can close cash-only sessions.
        actuals[
            (PaymentMethod.CASH.value, "")
        ] = Decimal(str(payload.actual_cash))

    existing_keys = {
        (channel.method.strip().upper(), channel.detail_key.strip().upper())
        for channel in channels
    }

    unknown_keys = set(actuals.keys()) - existing_keys

    if unknown_keys:
        unknown = ", ".join(
            f"{method}/{detail or 'DEFAULT'}"
            for method, detail in sorted(unknown_keys)
        )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Closing counts contain channels that are not part of this session: {unknown}.",
        )

    missing_keys = existing_keys - set(actuals.keys())

    if missing_keys:
        missing = ", ".join(
            f"{method}/{detail or 'DEFAULT'}"
            for method, detail in sorted(missing_keys)
        )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Please enter closing counts for every session channel. Missing: {missing}.",
        )

    now = datetime.now(timezone.utc)

    for channel in channels:
        key = (
            channel.method.strip().upper(),
            channel.detail_key.strip().upper(),
        )

        actual = actuals[key]

        summary = summarise_channel(
            db,
            organization_id=session.organization_id,
            branch_id=session.branch_id,
            session_date=session.session_date,
            method=channel.method,
            detail_key=channel.detail_key,
            opening_balance=channel.opening_balance,
        )

        expected = Decimal(str(summary["expected_balance"]))
        variance = actual - expected

        channel.expected_balance = expected
        channel.actual_balance = actual
        channel.variance = variance
        channel.closed_at = now
        channel.computed_at = now

        # Maintain legacy DailySession cash fields for existing clients.
        if (
            channel.method.strip().upper() == PaymentMethod.CASH.value
            and not channel.detail_key.strip()
        ):
            session.expected_cash = expected
            session.actual_cash = actual
            session.variance = variance

    session.status = "CLOSED"
    session.close_type = "MANUAL"
    session.closed_by_user_id = current_user.id
    session.closed_at = now
    session.auto_closed_at = None

    if payload.notes is not None:
        session.notes = payload.notes

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(session)
    return session


# ---------------------------------------------------------------------------
# RESUME SESSION
# ---------------------------------------------------------------------------

@router.post(
    "/{session_id}/resume",
    response_model=DailySessionResponse,
)
def resume_session(
    session_id: UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_RESUME)

    # First read the session to identify its branch.
    initial_session = db.execute(
        select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if initial_session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Daily session not found.",
        )

    # Use the same lock order as opening: branch first, then session.
    branch = db.execute(
        select(Branch)
        .where(
            Branch.id == initial_session.branch_id,
            Branch.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if branch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Branch not found.",
        )

    _assert_branch_access(current_user, branch)

    session = db.execute(
        select(DailySession)
        .where(
            DailySession.id == session_id,
            DailySession.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Daily session not found.",
        )

    today = branch_today(branch.timezone)

    if session.session_date != today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only today's session can be resumed.",
        )

    if session.status == "OPEN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This session is already open.",
        )

    if session.close_type == "AUTO":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Automatically closed sessions cannot be resumed.",
        )

    other_open_sessions = db.execute(
        select(DailySession).where(
            DailySession.organization_id == current_user.organization_id,
            DailySession.branch_id == session.branch_id,
            DailySession.session_date == session.session_date,
            DailySession.status == "OPEN",
            DailySession.id != session.id,
        )
    ).scalars().all()

    if other_open_sessions:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another session is already open for this branch today.",
        )

    now = datetime.now(timezone.utc)

    session.status = "OPEN"
    session.closed_by_user_id = None
    session.closed_at = None
    session.auto_closed_at = None
    session.close_type = "MANUAL"
    session.resumed_count = (session.resumed_count or 0) + 1

    for channel in _get_session_channels(db, session.id):
        channel.actual_balance = None
        channel.variance = None
        channel.expected_balance = None
        channel.closed_at = None
        channel.computed_at = None

    session.expected_cash = None
    session.actual_cash = None
    session.variance = None

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(session)
    return session


# ---------------------------------------------------------------------------
# LIST SESSIONS
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=list[DailySessionResponse],
)
def list_sessions(
    branch_id: Optional[UUID] = None,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_VIEW)

    stmt = select(DailySession).where(
        DailySession.organization_id == current_user.organization_id
    )

    if current_user.role == Role.OWNER:
        if branch_id is not None:
            branch = db.execute(
                select(Branch).where(
                    Branch.id == branch_id,
                    Branch.organization_id == current_user.organization_id,
                )
            ).scalar_one_or_none()

            if branch is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Branch not found.",
                )

            stmt = stmt.where(DailySession.branch_id == branch_id)

    else:
        if current_user.branch_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not assigned to a branch.",
            )

        if branch_id is not None and branch_id != current_user.branch_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this branch.",
            )

        stmt = stmt.where(
            DailySession.branch_id == current_user.branch_id
        )

    stmt = stmt.order_by(
        DailySession.session_date.desc(),
        DailySession.opened_at.desc(),
    )

    return db.execute(stmt).scalars().all()


# ---------------------------------------------------------------------------
# GET ONE SESSION
# ---------------------------------------------------------------------------

@router.get(
    "/{session_id}",
    response_model=DailySessionResponse,
)
def get_session(
    session_id: UUID,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_active_user),
):
    _require_role(current_user, _ALLOWED_VIEW)

    session, _branch = _get_session_and_branch(
        db,
        session_id,
        current_user,
    )

    return session
