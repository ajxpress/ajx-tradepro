"""
Cashier drawer-to-drawer transfers.

A transfer moves physical cash from one cashier's OPEN drawer to another
cashier's OPEN drawer within the same DailySession. It is NOT a sale,
NOT an expense, NOT a refund. Net effect on the branch's total cash: 0.

Lifecycle:
  PENDING    — initiated by cashier A (or manager); does not affect drawer balances
  CONFIRMED  — cash actually moved; source drawer expected ↓, target ↑
  CANCELLED  — no cash moved

Permission model:
  - Any cashier can initiate a transfer from their OWN shift
  - Managers can initiate from any shift
  - The TARGET cashier confirms receipt (or a manager confirms on their behalf)
  - Either party (or a manager) can cancel while PENDING

Endpoints:
  POST   /cashier-transfers                     create (PENDING)
  GET    /cashier-transfers                     list (filterable)
  GET    /cashier-transfers/{id}                detail
  POST   /cashier-transfers/{id}/confirm        confirm; cash moves
  POST   /cashier-transfers/{id}/cancel         cancel; no cash moves
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.cashier_shift import CashierShift
from app.models.cashier_transfer import CashierTransfer
from app.models.enums import Role
from app.models.user import User
from app.services import audit as audit_svc
from app.services import cashier_shift as shift_svc

router = APIRouter(prefix="/cashier-transfers", tags=["cashier_transfers"])

_MANAGER_ROLES = (Role.OWNER, Role.MANAGER, Role.SUPER_ADMIN)


# ===========================================================================
# Schemas
# ===========================================================================
class TransferResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    session_id: UUID
    source_shift_id: UUID
    target_shift_id: UUID
    amount: Decimal
    reason: Optional[str] = None
    status: str
    initiated_by_user_id: UUID
    initiated_at: datetime
    confirmed_by_user_id: Optional[UUID] = None
    confirmed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancel_reason: Optional[str] = None

    model_config = {"from_attributes": True}


class CreateTransferRequest(BaseModel):
    branch_id: UUID
    source_shift_id: UUID
    target_shift_id: UUID
    amount: Decimal = Field(..., gt=0)
    reason: Optional[str] = Field(default=None, max_length=500)


class CancelTransferRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


# ===========================================================================
# POST / — create a PENDING transfer
# ===========================================================================
@router.post("", response_model=TransferResponse, status_code=201)
def create_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("take_payment")),
    payload: CreateTransferRequest,
) -> TransferResponse:
    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    # Authorization: cashier can only initiate from their own shift
    if current_user.role not in _MANAGER_ROLES:
        source = db.get(CashierShift, payload.source_shift_id)
        if not source or source.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Cashiers can only initiate transfers from their own shift",
            )

    try:
        transfer = shift_svc.create_transfer(
            db,
            organization_id=current_user.organization_id,
            branch_id=payload.branch_id,
            source_shift_id=payload.source_shift_id,
            target_shift_id=payload.target_shift_id,
            amount=payload.amount,
            reason=payload.reason,
            initiated_by_user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_TRANSFER_CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_transfer",
        entity_id=str(transfer.id),
        description=(
            f"Initiated transfer of {transfer.amount} "
            f"from shift {transfer.source_shift_id} to {transfer.target_shift_id}"
        ),
        reason=payload.reason,
        after={
            "status": "PENDING",
            "amount": str(transfer.amount),
        },
    )

    db.commit()
    db.refresh(transfer)
    return TransferResponse.model_validate(transfer)


# ===========================================================================
# GET / — list transfers (filterable)
# ===========================================================================
@router.get("", response_model=list[TransferResponse])
def list_transfers(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_reports")),
    branch_id: Optional[UUID] = None,
    session_id: Optional[UUID] = None,
    status: Optional[str] = Query(default=None, pattern="^(PENDING|CONFIRMED|CANCELLED)$"),
) -> list[TransferResponse]:
    target_branch = branch_id or current_user.branch_id
    if not target_branch:
        raise HTTPException(status_code=400, detail="branch_id is required")

    branch = db.get(Branch, target_branch)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    q = select(CashierTransfer).where(
        CashierTransfer.organization_id == current_user.organization_id,
        CashierTransfer.branch_id == target_branch,
    )
    if session_id:
        q = q.where(CashierTransfer.session_id == session_id)
    if status:
        q = q.where(CashierTransfer.status == status)

    rows = db.execute(q.order_by(CashierTransfer.initiated_at.desc())).scalars().all()
    return [TransferResponse.model_validate(t) for t in rows]


# ===========================================================================
# GET /{id}
# ===========================================================================
@router.get("/{transfer_id}", response_model=TransferResponse)
def get_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
) -> TransferResponse:
    transfer = db.execute(
        select(CashierTransfer).where(
            CashierTransfer.id == transfer_id,
            CashierTransfer.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")

    # Access: participant (either cashier) or manager
    is_participant = current_user.id in (
        db.get(CashierShift, transfer.source_shift_id).user_id
        if db.get(CashierShift, transfer.source_shift_id) else None,
        db.get(CashierShift, transfer.target_shift_id).user_id
        if db.get(CashierShift, transfer.target_shift_id) else None,
    )
    if not is_participant and current_user.role not in _MANAGER_ROLES:
        raise HTTPException(status_code=403, detail="Access denied")

    return TransferResponse.model_validate(transfer)


# ===========================================================================
# POST /{id}/confirm
# ===========================================================================
@router.post("/{transfer_id}/confirm", response_model=TransferResponse)
def confirm_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
) -> TransferResponse:
    transfer = db.execute(
        select(CashierTransfer)
        .where(
            CashierTransfer.id == transfer_id,
            CashierTransfer.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")

    if transfer.status != "PENDING":
        raise HTTPException(
            status_code=400, detail=f"Transfer is {transfer.status}, not PENDING"
        )

    # Who can confirm?
    #   - target shift's cashier (they physically received the cash)
    #   - a manager/owner
    target_shift = db.get(CashierShift, transfer.target_shift_id)
    can_confirm = (
        (target_shift and target_shift.user_id == current_user.id)
        or current_user.role in _MANAGER_ROLES
    )
    if not can_confirm:
        raise HTTPException(
            status_code=403,
            detail="Only the target cashier or a manager can confirm this transfer",
        )

    try:
        shift_svc.confirm_transfer(
            db,
            transfer=transfer,
            confirmed_by_user_id=current_user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_TRANSFER_CONFIRM,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_transfer",
        entity_id=str(transfer.id),
        description=f"Confirmed transfer of {transfer.amount}",
        before={"status": "PENDING"},
        after={"status": "CONFIRMED"},
    )

    db.commit()
    db.refresh(transfer)
    return TransferResponse.model_validate(transfer)


# ===========================================================================
# POST /{id}/cancel
# ===========================================================================
@router.post("/{transfer_id}/cancel", response_model=TransferResponse)
def cancel_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
    payload: CancelTransferRequest,
) -> TransferResponse:
    transfer = db.execute(
        select(CashierTransfer)
        .where(
            CashierTransfer.id == transfer_id,
            CashierTransfer.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")

    if transfer.status != "PENDING":
        raise HTTPException(
            status_code=400, detail=f"Transfer is {transfer.status}, not PENDING"
        )

    # Who can cancel?
    #   - initiator (they changed their mind)
    #   - manager/owner
    can_cancel = (
        transfer.initiated_by_user_id == current_user.id
        or current_user.role in _MANAGER_ROLES
    )
    if not can_cancel:
        raise HTTPException(
            status_code=403,
            detail="Only the initiator or a manager can cancel this transfer",
        )

    try:
        shift_svc.cancel_transfer(
            db,
            transfer=transfer,
            cancelled_by_user_id=current_user.id,
            cancel_reason=payload.reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    audit_svc.log_audit(
        db,
        action=AuditAction.CASHIER_TRANSFER_CANCEL,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="cashier_transfer",
        entity_id=str(transfer.id),
        description=f"Cancelled transfer of {transfer.amount}",
        reason=payload.reason,
        before={"status": "PENDING"},
        after={"status": "CANCELLED"},
    )

    db.commit()
    db.refresh(transfer)
    return TransferResponse.model_validate(transfer)