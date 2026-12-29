"""
Cashier shift routes.

State machine (Phase 4C-1):
  OPEN
    ├─ close (variance == 0)         → CLOSED
    ├─ close (variance != 0)         → PENDING_APPROVAL
    └─ auto-close by midnight        → CLOSED_AUTO_UNRECONCILED
         └─ reconcile
              ├─ variance == 0       → CLOSED
              └─ variance != 0       → PENDING_APPROVAL
  PENDING_APPROVAL
    └─ approve                       → CLOSED

close_type values:
  MANUAL — cashier closed their own shift
  FORCE  — manager/owner closed another cashier's shift
  AUTO   — midnight scheduler

ROUTE ORDER MATTERS:
  /active and /list MUST be declared BEFORE /{shift_id}, otherwise FastAPI
  matches "/list" against the {shift_id} UUID path parameter and returns 422.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.cashier_shift import CashierShift
from app.models.daily_session import DailySession
from app.models.enums import PaymentMethod, Role
from app.models.session_payment_channel import SessionPaymentChannel
from app.models.user import User
from app.services import audit as audit_svc
from app.services import cashier_shift as shift_svc
from app.services.branch_time import branch_today

router = APIRouter(prefix="/cashier-shifts", tags=["cashier_shifts"])

_MANAGER_ROLES = (Role.OWNER, Role.MANAGER, Role.SUPER_ADMIN)


# ===========================================================================
# Schemas
# ===========================================================================
class ShiftResponse(BaseModel):
    id: UUID
    session_id: UUID
    user_id: UUID
    cashier_name: Optional[str] = None  # <--- ADDED
    status: str
    opening_cash: Decimal
    expected_cash: Optional[Decimal] = None
    actual_cash: Optional[Decimal] = None
    variance: Optional[Decimal] = None
    opened_at: datetime
    closed_at: Optional[datetime] = None
    close_type: str
    close_reason: Optional[str] = None
    approved_by_user_id: Optional[UUID] = None
    approved_at: Optional[datetime] = None
    approval_notes: Optional[str] = None
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class OpenShiftRequest(BaseModel):
    branch_id: UUID
    opening_cash: Decimal = Field(..., ge=0)


class CloseShiftRequest(BaseModel):
    actual_cash: Decimal = Field(..., ge=0)
    notes: Optional[str] = None


class ForceCloseShiftRequest(BaseModel):
    actual_cash: Decimal = Field(..., ge=0)
    reason: str = Field(..., min_length=3, max_length=500)
    notes: Optional[str] = None


class ReconcileShiftRequest(BaseModel):
    actual_cash: Decimal = Field(..., ge=0)
    notes: Optional[str] = None


class ApproveShiftRequest(BaseModel):
    notes: Optional[str] = Field(default=None, max_length=500)


class CurrentShiftResponse(BaseModel):
    shift: Optional[ShiftResponse] = None
    expected_cash: Optional[Decimal] = None


# ===========================================================================
# POST /open
# ===========================================================================
@router.post("/open", response_model=ShiftResponse, status_code=201)
def open_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("take_payment")),
    payload: OpenShiftRequest,
) -> ShiftResponse:
    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    if current_user.role == Role.CASHIER and current_user.branch_id != payload.branch_id:
        raise HTTPException(
            status_code=403,
            detail="Cashiers can only open shifts in their own branch",
        )

    try:
        shift = shift_svc.open_shift(
            db,
            organization_id=current_user.organization_id,
            branch_id=payload.branch_id,
            user_id=current_user.id,
            opening_cash=payload.opening_cash,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    db.refresh(shift)
    return _to_response(db, shift)


# ===========================================================================
# GET /current
# ===========================================================================
@router.get("/current", response_model=CurrentShiftResponse)
def get_current_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: Optional[UUID] = None,
) -> CurrentShiftResponse:
    target_branch = branch_id or current_user.branch_id
    if not target_branch:
        return CurrentShiftResponse()

    shift = shift_svc.get_current_shift(
        db, user_id=current_user.id, branch_id=target_branch
    )
    if not shift:
        return CurrentShiftResponse()

    expected = shift_svc.get_shift_expected_cash(db, shift)
    return CurrentShiftResponse(
        shift=_to_response(db, shift),
        expected_cash=expected,
    )


# ===========================================================================
# POST /{id}/close — cashier closes own shift
# ===========================================================================
@router.post("/{shift_id}/close", response_model=ShiftResponse)
def close_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
    payload: CloseShiftRequest,
) -> ShiftResponse:
    shift = _lock_shift(db, shift_id, current_user.organization_id)
    _assert_open(shift)

    if shift.user_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only close your own shift. Managers must use force-close.",
        )

    _apply_close(
        db,
        shift=shift,
        actual_cash=payload.actual_cash,
        closed_by_user_id=current_user.id,
        close_type="MANUAL",
        close_reason=None,
        notes=payload.notes,
    )

    db.commit()
    db.refresh(shift)
    return _to_response(db, shift)


# ===========================================================================
# POST /{id}/force-close
# ===========================================================================
@router.post("/{shift_id}/force-close", response_model=ShiftResponse)
def force_close_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
    payload: ForceCloseShiftRequest,
) -> ShiftResponse:
    if current_user.role not in _MANAGER_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only owner/manager can force-close another cashier's shift",
        )

    shift = _lock_shift(db, shift_id, current_user.organization_id)
    _assert_open(shift)

    close_type = "MANUAL" if shift.user_id == current_user.id else "FORCE"

    before = {
        "status": shift.status,
        "expected_cash": str(shift.expected_cash) if shift.expected_cash else None,
    }

    _apply_close(
        db,
        shift=shift,
        actual_cash=payload.actual_cash,
        closed_by_user_id=current_user.id,
        close_type=close_type,
        close_reason=payload.reason,
        notes=payload.notes,
    )

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_SHIFT_FORCE_CLOSE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_shift",
        entity_id=str(shift.id),
        description=f"Force-closed shift for user {shift.user_id}",
        reason=payload.reason,
        before=before,
        after={
            "status": shift.status,
            "actual_cash": str(shift.actual_cash),
            "variance": str(shift.variance) if shift.variance is not None else None,
            "close_type": shift.close_type,
        },
    )

    db.commit()
    db.refresh(shift)
    return _to_response(db, shift)


# ===========================================================================
# POST /{id}/reconcile
# ===========================================================================
@router.post("/{shift_id}/reconcile", response_model=ShiftResponse)
def reconcile_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
    payload: ReconcileShiftRequest,
) -> ShiftResponse:
    if current_user.role not in _MANAGER_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only owner/manager can reconcile auto-closed shifts",
        )

    shift = _lock_shift(db, shift_id, current_user.organization_id)
    if shift.status != "CLOSED_AUTO_UNRECONCILED":
        raise HTTPException(
            status_code=400,
            detail=f"Shift is {shift.status}, not CLOSED_AUTO_UNRECONCILED",
        )

    expected = shift.expected_cash or Decimal("0.00")
    variance = payload.actual_cash - expected

    shift.actual_cash = payload.actual_cash
    shift.variance = variance
    shift.closed_by_user_id = current_user.id
    if payload.notes:
        shift.notes = ((shift.notes or "") + "\n" + payload.notes).strip()

    shift.status = "CLOSED" if variance == Decimal("0.00") else "PENDING_APPROVAL"

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_SHIFT_RECONCILE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_shift",
        entity_id=str(shift.id),
        description=f"Reconciled auto-closed shift (variance {variance})",
        before={"status": "CLOSED_AUTO_UNRECONCILED"},
        after={
            "status": shift.status,
            "actual_cash": str(shift.actual_cash),
            "variance": str(shift.variance),
        },
    )

    _sync_auto_closed_session_from_shifts(db, shift.session_id)

    db.commit()
    db.refresh(shift)
    return _to_response(db, shift)


# ===========================================================================
# POST /{id}/approve
# ===========================================================================
@router.post("/{shift_id}/approve", response_model=ShiftResponse)
def approve_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
    payload: ApproveShiftRequest,
) -> ShiftResponse:
    if current_user.role not in _MANAGER_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only owner/manager can approve variance",
        )

    shift = _lock_shift(db, shift_id, current_user.organization_id)
    if shift.status != "PENDING_APPROVAL":
        raise HTTPException(
            status_code=400,
            detail=f"Shift is {shift.status}, not PENDING_APPROVAL",
        )

    shift.status = "CLOSED"
    shift.approved_by_user_id = current_user.id
    shift.approved_at = datetime.now(timezone.utc)
    if payload.notes:
        shift.approval_notes = payload.notes

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_SHIFT_APPROVE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_shift",
        entity_id=str(shift.id),
        description=f"Approved variance {shift.variance}",
        before={"status": "PENDING_APPROVAL"},
        after={"status": "CLOSED", "approved_by_user_id": str(current_user.id)},
    )

    _sync_auto_closed_session_from_shifts(db, shift.session_id)

    db.commit()
    db.refresh(shift)
    return _to_response(db, shift)


# ===========================================================================
# GET /active — MUST come before /{shift_id}
# ===========================================================================
@router.get("/active", response_model=list[ShiftResponse])
def list_active_shifts(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_reports")),
    branch_id: Optional[UUID] = None,
) -> list[ShiftResponse]:
    target_branch = branch_id or current_user.branch_id
    branch = db.get(Branch, target_branch) if target_branch else None
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    today = branch_today(branch.timezone)

    shifts = db.execute(
        select(CashierShift)
        .join(DailySession, DailySession.id == CashierShift.session_id)
        .where(
            CashierShift.organization_id == current_user.organization_id,
            CashierShift.branch_id == branch.id,
            CashierShift.status == "OPEN",
            DailySession.session_date == today,
        )
        .order_by(CashierShift.opened_at.asc())
    ).scalars().all()

    return [_to_response(db, s) for s in shifts]


# ===========================================================================
# GET /list — MUST come before /{shift_id}
# List shifts by status (for reconciliation + approval queues)
# ===========================================================================
@router.get("/list", response_model=list[ShiftResponse])
def list_shifts_by_status(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_reports")),
    branch_id: Optional[UUID] = None,
    status: Optional[str] = None,
) -> list[ShiftResponse]:
    target_branch = branch_id or current_user.branch_id
    branch = db.get(Branch, target_branch) if target_branch else None
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    q = select(CashierShift).where(
        CashierShift.organization_id == current_user.organization_id,
        CashierShift.branch_id == branch.id,
    )
    if status:
        q = q.where(CashierShift.status == status)
    q = q.order_by(CashierShift.opened_at.desc()).limit(100)

    shifts = db.execute(q).scalars().all()
    return [_to_response(db, s) for s in shifts]


# ===========================================================================
# GET /{id} — MUST come AFTER /active and /list
# ===========================================================================
@router.get("/{shift_id}", response_model=CurrentShiftResponse)
def get_shift_detail(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
) -> CurrentShiftResponse:
    shift = db.execute(
        select(CashierShift).where(
            CashierShift.id == shift_id,
            CashierShift.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    if shift.user_id != current_user.id and current_user.role not in _MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Access denied")

    expected = (
        shift_svc.get_shift_expected_cash(db, shift)
        if shift.status == "OPEN"
        else None
    )
    return CurrentShiftResponse(
        shift=_to_response(db, shift),
        expected_cash=expected,
    )


# ===========================================================================
# Helpers
# ===========================================================================
def _sync_auto_closed_session_from_shifts(db: Session, session_id: UUID) -> None:
    """
    Roll reconciled cashier shift totals back onto an AUTO-closed DailySession
    and its default CASH SessionPaymentChannel row once all shifts for that
    session have been reconciled (no OPEN or CLOSED_AUTO_UNRECONCILED shifts left).

    Never overwrites manually closed sessions.
    """
    session = db.execute(
        select(DailySession)
        .where(DailySession.id == session_id)
        .with_for_update()
    ).scalar_one_or_none()

    if not session or session.status != "CLOSED" or session.close_type != "AUTO":
        return

    shifts = db.execute(
        select(CashierShift).where(CashierShift.session_id == session.id)
    ).scalars().all()

    if not shifts:
        return

    # Wait until every shift has been counted/reconciled
    if any(
        s.status in ("OPEN", "CLOSED_AUTO_UNRECONCILED") or s.actual_cash is None
        for s in shifts
    ):
        return

    total_expected = sum(
        (Decimal(str(s.expected_cash or 0)) for s in shifts),
        Decimal("0.00"),
    )
    total_actual = sum(
        (Decimal(str(s.actual_cash or 0)) for s in shifts),
        Decimal("0.00"),
    )
    total_variance = total_actual - total_expected

    session.expected_cash = total_expected
    session.actual_cash = total_actual
    session.variance = total_variance

    shift_notes = []
    for s in shifts:
        for raw_note in (s.notes, s.approval_notes):
            if not raw_note:
                continue
            for line in raw_note.splitlines():
                cleaned = line.strip()
                if (
                    cleaned
                    and cleaned != "Auto-closed by system at end of business day."
                    and cleaned not in shift_notes
                ):
                    shift_notes.append(cleaned)

    if shift_notes:
        session.notes = " | ".join(shift_notes)

    cash_channel = db.execute(
        select(SessionPaymentChannel).where(
            SessionPaymentChannel.session_id == session.id,
            SessionPaymentChannel.method == PaymentMethod.CASH.value,
            SessionPaymentChannel.detail_key == "",
        )
    ).scalar_one_or_none()

    if cash_channel:
        cash_channel.expected_balance = total_expected
        cash_channel.actual_balance = total_actual
        cash_channel.variance = total_variance
        cash_channel.computed_at = datetime.now(timezone.utc)


def _to_response(db: Session, shift: CashierShift) -> ShiftResponse:
    """Helper to attach the cashier's name to the response."""
    res = ShiftResponse.model_validate(shift)
    user = db.get(User, shift.user_id)
    if user:
        res.cashier_name = user.full_name or user.email
    return res


def _lock_shift(db: Session, shift_id: UUID, org_id: UUID) -> CashierShift:
    shift = db.execute(
        select(CashierShift)
        .where(
            CashierShift.id == shift_id,
            CashierShift.organization_id == org_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")
    return shift


def _assert_open(shift: CashierShift) -> None:
    if shift.status != "OPEN":
        raise HTTPException(status_code=400, detail=f"Shift is {shift.status}")


def _apply_close(
    db: Session,
    *,
    shift: CashierShift,
    actual_cash: Decimal,
    closed_by_user_id: UUID,
    close_type: str,
    close_reason: Optional[str],
    notes: Optional[str],
) -> None:
    """
    Close path. Sets expected/actual/variance, then decides new status
    based on variance. verification_mode enforcement ships in Batch 3.
    """
    shift_svc.close_shift(
        db,
        shift=shift,
        actual_cash=actual_cash,
        closed_by_user_id=closed_by_user_id,
        notes=notes,
        close_type=close_type,
    )
    if close_reason:
        shift.close_reason = close_reason

    if shift.variance is not None and shift.variance != Decimal("0.00"):
        shift.status = "PENDING_APPROVAL"
    else:
        shift.status = "CLOSED"