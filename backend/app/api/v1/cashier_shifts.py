from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.branch import Branch
from app.models.cashier_shift import CashierShift
from app.models.enums import Role
from app.models.user import User
from app.services import cashier_shift as shift_svc
from app.services.branch_time import branch_today
from app.models.daily_session import DailySession

router = APIRouter(prefix="/cashier-shifts", tags=["cashier_shifts"])


# ===========================================================================
# Schemas
# ===========================================================================
class ShiftResponse(BaseModel):
    id: UUID
    session_id: UUID
    user_id: UUID
    status: str
    opening_cash: Decimal
    expected_cash: Optional[Decimal] = None
    actual_cash: Optional[Decimal] = None
    variance: Optional[Decimal] = None
    opened_at: datetime
    closed_at: Optional[datetime] = None
    close_type: str
    notes: Optional[str] = None

    model_config = {"from_attributes": True}


class OpenShiftRequest(BaseModel):
    branch_id: UUID
    opening_cash: Decimal = Field(..., ge=0)


class CloseShiftRequest(BaseModel):
    actual_cash: Decimal = Field(..., ge=0)
    notes: Optional[str] = None


class CurrentShiftResponse(BaseModel):
    shift: Optional[ShiftResponse] = None
    expected_cash: Optional[Decimal] = None


# ===========================================================================
# POST /open — Cashier opens their shift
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

    # Cashiers can only open for their own branch; managers/owners can open for any branch (still restricted to their org)
    if current_user.role == Role.CASHIER and current_user.branch_id != payload.branch_id:
        raise HTTPException(status_code=403, detail="Cashiers can only open shifts in their own branch")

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
    return ShiftResponse.model_validate(shift)


# ===========================================================================
# GET /current — Get the current user's open shift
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
        shift=ShiftResponse.model_validate(shift),
        expected_cash=expected,
    )


# ===========================================================================
# POST /{id}/close — Cashier closes their shift
# ===========================================================================
@router.post("/{shift_id}/close", response_model=ShiftResponse)
def close_shift(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    shift_id: UUID,
    payload: CloseShiftRequest,
) -> ShiftResponse:
    shift = db.execute(
        select(CashierShift)
        .where(
            CashierShift.id == shift_id,
            CashierShift.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=404, detail="Shift not found")

    if shift.status != "OPEN":
        raise HTTPException(status_code=400, detail=f"Shift is {shift.status}")

    # Only the shift owner or a manager/owner can close
    is_owner = shift.user_id == current_user.id
    is_manager = current_user.role in (Role.OWNER, Role.MANAGER)
    if not (is_owner or is_manager):
        raise HTTPException(status_code=403, detail="You can only close your own shift")

    shift_svc.close_shift(
        db,
        shift=shift,
        actual_cash=payload.actual_cash,
        closed_by_user_id=current_user.id,
        notes=payload.notes,
        close_type="MANUAL",
    )

    db.commit()
    db.refresh(shift)
    return ShiftResponse.model_validate(shift)


# ===========================================================================
# GET /active — List all currently open shifts (manager view)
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

    return [ShiftResponse.model_validate(s) for s in shifts]


# ===========================================================================
# GET /{id} — Single shift detail with live expected cash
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

    # Access: shift owner, or manager/owner
    if shift.user_id != current_user.id and current_user.role not in (Role.OWNER, Role.MANAGER):
        raise HTTPException(status_code=403, detail="Access denied")

    expected = shift_svc.get_shift_expected_cash(db, shift) if shift.status == "OPEN" else None
    return CurrentShiftResponse(
        shift=ShiftResponse.model_validate(shift),
        expected_cash=expected,
    )