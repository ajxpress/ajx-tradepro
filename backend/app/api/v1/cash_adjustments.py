"""
Cash adjustments — petty cash, bank deposits, owner draws, injections.

An adjustment is a signed ledger entry that affects a cashier's drawer or
a session's cash on hand, but is neither a sale nor an expense.

Sign convention (amount carries the sign):
  PETTY_CASH       negative — small cash paid out for minor items
  BANK_DEPOSIT     negative — cash physically leaves the business
  OWNER_DRAW       negative — owner takes cash
  CASH_INJECTION   positive — owner/manager adds cash for change
  OTHER            caller decides; reason is required

Permission model:
  - Cashiers can create PETTY_CASH only, and only against their OWN OPEN shift
  - Managers/owners can create any type against any OPEN shift or the session
  - No confirmation step; adjustments are journaled immediately and audited
  - Adjustments are IMMUTABLE after creation. Corrections are new adjustments.

Endpoints:
  POST   /cash-adjustments             create
  GET    /cash-adjustments             list (filterable)
  GET    /cash-adjustments/{id}        detail
"""
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.cash_adjustment import CashAdjustment
from app.models.cashier_shift import CashierShift
from app.models.enums import Role
from app.models.user import User
from app.services import audit as audit_svc
from app.services import cashier_shift as shift_svc

router = APIRouter(prefix="/cash-adjustments", tags=["cash_adjustments"])

_MANAGER_ROLES = (Role.OWNER, Role.MANAGER, Role.SUPER_ADMIN)

# Cashiers may only record these types against their own drawer
_CASHIER_ALLOWED_TYPES = {"PETTY_CASH"}

# Types where the sign is enforced by type (not caller choice).
# If the user submits the wrong sign, we auto-correct and flag in the response.
# This prevents the classic "bank deposit that adds cash" bug.
_SIGN_BY_TYPE = {
    "PETTY_CASH": -1,
    "BANK_DEPOSIT": -1,
    "OWNER_DRAW": -1,
    "CASH_INJECTION": +1,
    # OTHER: caller decides, sign preserved as-is
}


# ===========================================================================
# Schemas
# ===========================================================================
class AdjustmentResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    session_id: Optional[UUID] = None
    shift_id: Optional[UUID] = None
    adjustment_type: str
    amount: Decimal
    reason: str
    recorded_by_user_id: UUID
    recorded_at: datetime

    model_config = {"from_attributes": True}


class CreateAdjustmentRequest(BaseModel):
    branch_id: UUID
    session_id: Optional[UUID] = None
    shift_id: Optional[UUID] = None
    adjustment_type: str = Field(
        ...,
        pattern="^(PETTY_CASH|BANK_DEPOSIT|OWNER_DRAW|CASH_INJECTION|OTHER)$",
    )
    amount: Decimal = Field(..., description="Signed amount; 0 rejected")
    reason: str = Field(..., min_length=3, max_length=500)


# ===========================================================================
# POST / — create
# ===========================================================================
@router.post("", response_model=AdjustmentResponse, status_code=201)
def create_adjustment(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("take_payment")),
    payload: CreateAdjustmentRequest,
) -> AdjustmentResponse:
    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    amount = payload.amount

    # Enforce sign by type — auto-correct if needed, don't silently store the wrong sign
    expected_sign = _SIGN_BY_TYPE.get(payload.adjustment_type)
    if expected_sign is not None:
        if expected_sign < 0 and amount > 0:
            amount = -amount
        elif expected_sign > 0 and amount < 0:
            amount = -amount
    # OTHER: leave as submitted

    if amount == 0:
        raise HTTPException(status_code=400, detail="Adjustment amount cannot be zero")

    # Authorization + scope checks
    if current_user.role not in _MANAGER_ROLES:
        # Cashiers: only PETTY_CASH, only their own shift
        if payload.adjustment_type not in _CASHIER_ALLOWED_TYPES:
            raise HTTPException(
                status_code=403,
                detail="Cashiers can only record PETTY_CASH adjustments",
            )
        if not payload.shift_id:
            raise HTTPException(
                status_code=400,
                detail="shift_id is required for cashier adjustments",
            )
        shift = db.get(CashierShift, payload.shift_id)
        if not shift or shift.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Cashiers can only adjust their own shift",
            )
    # Managers: any type, any shift in their org/branch (verified below by service)

    try:
        adjustment = shift_svc.create_adjustment(
            db,
            organization_id=current_user.organization_id,
            branch_id=payload.branch_id,
            session_id=payload.session_id,
            shift_id=payload.shift_id,
            adjustment_type=payload.adjustment_type,
            amount=amount,
            reason=payload.reason,
            recorded_by_user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    audit_svc.log_audit(
        db,
        action=AuditAction.CASH_ADJUSTMENT_CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cash_adjustment",
        entity_id=str(adjustment.id),
        description=(
            f"Recorded {adjustment.adjustment_type} of {adjustment.amount} "
            f"(shift {adjustment.shift_id})"
        ),
        reason=adjustment.reason,
        after={
            "adjustment_type": adjustment.adjustment_type,
            "amount": str(adjustment.amount),
        },
    )

    db.commit()
    db.refresh(adjustment)
    return AdjustmentResponse.model_validate(adjustment)


# ===========================================================================
# GET / — list (filterable)
# ===========================================================================
@router.get("", response_model=list[AdjustmentResponse])
def list_adjustments(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_reports")),
    branch_id: Optional[UUID] = None,
    session_id: Optional[UUID] = None,
    shift_id: Optional[UUID] = None,
    adjustment_type: Optional[str] = Query(
        default=None,
        pattern="^(PETTY_CASH|BANK_DEPOSIT|OWNER_DRAW|CASH_INJECTION|OTHER)$",
    ),
) -> list[AdjustmentResponse]:
    target_branch = branch_id or current_user.branch_id
    if not target_branch:
        raise HTTPException(status_code=400, detail="branch_id is required")

    branch = db.get(Branch, target_branch)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    q = select(CashAdjustment).where(
        CashAdjustment.organization_id == current_user.organization_id,
        CashAdjustment.branch_id == target_branch,
    )
    if session_id:
        q = q.where(CashAdjustment.session_id == session_id)
    if shift_id:
        q = q.where(CashAdjustment.shift_id == shift_id)
    if adjustment_type:
        q = q.where(CashAdjustment.adjustment_type == adjustment_type)

    rows = db.execute(
        q.order_by(CashAdjustment.recorded_at.desc())
    ).scalars().all()
    return [AdjustmentResponse.model_validate(a) for a in rows]


# ===========================================================================
# GET /{id}
# ===========================================================================
@router.get("/{adjustment_id}", response_model=AdjustmentResponse)
def get_adjustment(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    adjustment_id: UUID,
) -> AdjustmentResponse:
    adj = db.execute(
        select(CashAdjustment).where(
            CashAdjustment.id == adjustment_id,
            CashAdjustment.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not adj:
        raise HTTPException(status_code=404, detail="Adjustment not found")

    # Access: recorder, or manager
    if adj.recorded_by_user_id != current_user.id and current_user.role not in _MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Access denied")

    return AdjustmentResponse.model_validate(adj)