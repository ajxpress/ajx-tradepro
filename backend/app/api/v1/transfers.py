from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.enums import MovementType, Role, TransferStatus
from app.models.product import Product
from app.models.stock_transfer import StockTransfer, StockTransferItem
from app.models.user import User
from app.schemas.stock_transfer import StockTransferCreate, StockTransferResponse
from app.services.stock import StockService

router = APIRouter(prefix="/transfers", tags=["transfers"])


@router.post("", response_model=StockTransferResponse, status_code=status.HTTP_201_CREATED)
def create_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: StockTransferCreate,
) -> StockTransferResponse:
    """
    Create a stock transfer between two branches.
    Starts in PENDING state — stock is not moved until dispatch.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Validate branches
    for b_id in [payload.from_branch_id, payload.to_branch_id]:
        branch = db.get(Branch, b_id)
        if not branch or branch.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail=f"Branch {b_id} not found")

    if payload.from_branch_id == payload.to_branch_id:
        raise HTTPException(status_code=400, detail="Cannot transfer to the same branch")

    count = db.query(StockTransfer).filter(
        StockTransfer.organization_id == current_user.organization_id
    ).count()
    transfer_number = f"TRF-{date.today().strftime('%Y%m%d')}-{count + 1:04d}"

    transfer = StockTransfer(
        organization_id=current_user.organization_id,
        from_branch_id=payload.from_branch_id,
        to_branch_id=payload.to_branch_id,
        transfer_number=transfer_number,
        status=TransferStatus.PENDING,
        created_by_user_id=current_user.id,
        notes=payload.notes,
    )
    db.add(transfer)
    db.flush()

    for item in payload.items:
        product = db.get(Product, item.product_id)
        if not product or product.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")

        db_item = StockTransferItem(
            organization_id=current_user.organization_id,
            transfer_id=transfer.id,
            product_id=item.product_id,
            base_unit_quantity=item.base_unit_quantity,
        )
        db.add(db_item)

    db.commit()
    db.refresh(transfer)
    return transfer


@router.post("/{transfer_id}/dispatch", response_model=StockTransferResponse)
def dispatch_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
) -> StockTransferResponse:
    """
    Dispatch a transfer. Deducts stock from the source branch (OUT).
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Transfer is {transfer.status.value}")

    # Deduct stock from source
    for item in transfer.items:
        product = db.get(Product, item.product_id)
        StockService._record_movement(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=transfer.from_branch_id,
            product=product,
            movement_type=MovementType.TRANSFER_OUT,
            qty_change=-item.base_unit_quantity,
            cost_per_base_unit=product.cost_per_base_unit(),
            reference_type="Transfer",
            reference_id=transfer.id,
            actor_user_id=current_user.id,
        )

    transfer.status = TransferStatus.IN_TRANSIT
    transfer.dispatched_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(transfer)
    return transfer


@router.post("/{transfer_id}/receive", response_model=StockTransferResponse)
def receive_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
) -> StockTransferResponse:
    """
    Receive a transfer. Adds stock to the destination branch (IN).
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.IN_TRANSIT:
        raise HTTPException(status_code=400, detail=f"Transfer is {transfer.status.value}, must be IN_TRANSIT to receive")

    # Add stock to destination
    for item in transfer.items:
        product = db.get(Product, item.product_id)
        StockService._record_movement(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=transfer.to_branch_id,
            product=product,
            movement_type=MovementType.TRANSFER_IN,
            qty_change=item.base_unit_quantity,
            cost_per_base_unit=product.cost_per_base_unit(),
            reference_type="Transfer",
            reference_id=transfer.id,
            actor_user_id=current_user.id,
        )

    transfer.status = TransferStatus.RECEIVED
    transfer.received_at = datetime.now(timezone.utc)
    transfer.received_by_user_id = current_user.id

    db.commit()
    db.refresh(transfer)
    return transfer