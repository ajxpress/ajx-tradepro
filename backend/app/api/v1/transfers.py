from datetime import date, datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, or_, and_
from sqlalchemy.orm import Session, selectinload

from app.api import deps
from app.models.branch import Branch
from app.models.enums import MovementType, Role, TransferStatus
from app.models.product import Product
from app.models.stock_transfer import StockTransfer, StockTransferItem
from app.models.user import User
from app.schemas.stock_transfer import StockTransferCreate, StockTransferResponse
from app.services.stock import StockService


router = APIRouter(prefix="/transfers", tags=["transfers"])


# ===========================================================================
# Shared: serialization helper
# ===========================================================================
def _serialize_transfer(t: StockTransfer) -> dict:
    return {
        "id": str(t.id),
        "transfer_number": t.transfer_number,
        "status": t.status.value if hasattr(t.status, "value") else str(t.status),
        "from_branch_id": str(t.from_branch_id),
        "from_branch_name": t.from_branch.name if t.from_branch else "Unknown",
        "to_branch_id": str(t.to_branch_id),
        "to_branch_name": t.to_branch.name if t.to_branch else "Unknown",
        "created_by_name": t.created_by.full_name if t.created_by else None,
        "received_by_name": t.received_by.full_name if t.received_by else None,
        "dispatched_at": t.dispatched_at.isoformat() if t.dispatched_at else None,
        "received_at": t.received_at.isoformat() if t.received_at else None,
        "cancelled_at": t.cancelled_at.isoformat() if t.cancelled_at else None,
        "rejection_reason": t.rejection_reason,
        "notes": t.notes,
        "created_at": t.created_at.isoformat(),
        "items": [
            {
                "id": str(item.id),
                "product_id": str(item.product_id),
                "product_name": item.product.name if item.product else "Unknown",
                "sku": item.product.sku if item.product else None,
                "base_unit": (
                    item.product.base_unit.value
                    if item.product and hasattr(item.product.base_unit, "value")
                    else (str(item.product.base_unit) if item.product else "PCS")
                ),
                "quantity": str(item.base_unit_quantity),
            }
            for item in t.items
        ],
    }


# ===========================================================================
# GET — list and detail (registered FIRST so they aren't shadowed)
# ===========================================================================
@router.get("")
def list_transfers(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    status_filter: Optional[str] = None,
    branch_id: Optional[UUID] = None,
    limit: int = 200,
):
    stmt = (
        select(StockTransfer)
        .where(StockTransfer.organization_id == current_user.organization_id)
        .options(
            selectinload(StockTransfer.items).selectinload(StockTransferItem.product),
            selectinload(StockTransfer.from_branch),
            selectinload(StockTransfer.to_branch),
            selectinload(StockTransfer.created_by),
            selectinload(StockTransfer.received_by),
        )
        .order_by(StockTransfer.created_at.desc())
        .limit(limit)
    )

    if status_filter:
        try:
            stmt = stmt.where(StockTransfer.status == TransferStatus(status_filter))
        except ValueError:
            pass

    if branch_id:
        stmt = stmt.where(
            or_(
                StockTransfer.from_branch_id == branch_id,
                StockTransfer.to_branch_id == branch_id,
            )
        )

    rows = db.execute(stmt).scalars().all()
    return [_serialize_transfer(t) for t in rows]


@router.get("/{transfer_id}")
def get_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
):
    transfer = db.execute(
        select(StockTransfer)
        .where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id,
        )
        .options(
            selectinload(StockTransfer.items).selectinload(StockTransferItem.product),
            selectinload(StockTransfer.from_branch),
            selectinload(StockTransfer.to_branch),
            selectinload(StockTransfer.created_by),
            selectinload(StockTransfer.received_by),
        )
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")

    return _serialize_transfer(transfer)


# ===========================================================================
# POST — create
# ===========================================================================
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
    Dispatch a transfer. Deducts stock from the source branch.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.PENDING:
        raise HTTPException(status_code=400, detail=f"Transfer is {transfer.status.value}")

    for item in transfer.items:
        product = db.get(Product, item.product_id)
        if not product:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")

        # Validate the product belongs to the source branch
        if product.branch_id != transfer.from_branch_id:
            raise HTTPException(
                status_code=400,
                detail=f"Product {product.name} does not belong to source branch",
            )

        # Validate enough stock
        if product.stock_quantity_base_units < item.base_unit_quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.name}. Available: {product.stock_quantity_base_units} {product.base_unit}, Requested: {item.base_unit_quantity}",
            )

        # Deduct from source cache immediately
        product.stock_quantity_base_units -= item.base_unit_quantity

        # Record ledger movement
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
    Receive a transfer. Adds stock to the destination branch,
    creating a product copy in the destination branch if it doesn't exist.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.IN_TRANSIT:
        raise HTTPException(
            status_code=400,
            detail=f"Transfer is {transfer.status.value}, must be IN_TRANSIT to receive",
        )

    # Import here to avoid circular import issues
    from app.models.product_price_tier import ProductPriceTier

    for item in transfer.items:
        source_product = db.get(Product, item.product_id)
        if not source_product:
            raise HTTPException(status_code=404, detail=f"Source product {item.product_id} not found")

        # Find existing product in destination branch
        dest_product = db.query(Product).filter(
            Product.organization_id == current_user.organization_id,
            Product.branch_id == transfer.to_branch_id,
            Product.sku == source_product.sku,
        ).first()

        if not dest_product:
            # =====================================================
            # CLONE the product into the destination branch
            # =====================================================
            dest_product = Product(
                organization_id=current_user.organization_id,
                branch_id=transfer.to_branch_id,
                name=source_product.name,
                sku=source_product.sku,
                category_id=source_product.category_id,
                brand=source_product.brand,
                model=source_product.model,
                description=source_product.description,
                base_unit=source_product.base_unit,
                quantity_precision=source_product.quantity_precision,
                buying_unit_name=source_product.buying_unit_name,
                units_per_buying_unit=source_product.units_per_buying_unit,
                buying_cost_per_unit=source_product.buying_cost_per_unit,
                is_serialized=source_product.is_serialized,
                warranty_period_days=source_product.warranty_period_days,
                tax_rate=source_product.tax_rate,
                reorder_level=source_product.reorder_level,
                minimum_wholesale_quantity=source_product.minimum_wholesale_quantity,
                stock_quantity_base_units=0,
                is_active=source_product.is_active,
            )
            db.add(dest_product)
            db.flush()

            # Clone price tiers
            for tier in source_product.price_tiers:
                new_tier = ProductPriceTier(
                    organization_id=current_user.organization_id,
                    product_id=dest_product.id,
                    tier_name=tier.tier_name,
                    base_unit_quantity=tier.base_unit_quantity,
                    price=tier.price,
                    wholesale_price=tier.wholesale_price,
                    is_default=tier.is_default,
                    sort_order=tier.sort_order,
                    is_active=True,
                )
                db.add(new_tier)

            db.flush()
            print(f"[TRANSFER] Cloned product {source_product.sku} to branch {transfer.to_branch_id}")

        # Add stock to destination
        dest_product.stock_quantity_base_units += item.base_unit_quantity

        # Record ledger movement
        StockService._record_movement(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=transfer.to_branch_id,
            product=dest_product,
            movement_type=MovementType.TRANSFER_IN,
            qty_change=item.base_unit_quantity,
            cost_per_base_unit=dest_product.cost_per_base_unit(),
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


# ===========================================================================
# POST — cancel (PENDING only)
# ===========================================================================
@router.post("/{transfer_id}/cancel")
def cancel_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.PENDING:
        raise HTTPException(
            status_code=400,
            detail=f"Only PENDING transfers can be cancelled. Current status: {transfer.status.value}",
        )

    transfer.status = TransferStatus.CANCELLED
    transfer.cancelled_at = datetime.now(timezone.utc)
    transfer.cancelled_by_user_id = current_user.id

    db.commit()
    db.refresh(transfer)
    return {"status": "success", "message": "Transfer cancelled"}


# ===========================================================================
# POST — reject (IN_TRANSIT only, reverses source deduction)
# ===========================================================================
class RejectTransferRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=500)


@router.post("/{transfer_id}/reject")
def reject_transfer(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    transfer_id: UUID,
    payload: RejectTransferRequest,
):
    """Reject an in-transit transfer. Reverses the source deduction."""
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    transfer = db.execute(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id,
            StockTransfer.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not transfer:
        raise HTTPException(status_code=404, detail="Transfer not found")
    if transfer.status != TransferStatus.IN_TRANSIT:
        raise HTTPException(
            status_code=400,
            detail=f"Only IN_TRANSIT transfers can be rejected. Current status: {transfer.status.value}",
        )

    for item in transfer.items:
        product = db.get(Product, item.product_id)
        if not product:
            continue

        # RESTORE the stock to the source branch (reverse the dispatch deduction)
        product.stock_quantity_base_units += item.base_unit_quantity

        # Record compensating ledger movement
        StockService._record_movement(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=transfer.from_branch_id,
            product=product,
            movement_type=MovementType.TRANSFER_IN,
            qty_change=item.base_unit_quantity,
            cost_per_base_unit=product.cost_per_base_unit(),
            reference_type="Transfer",
            reference_id=transfer.id,
            actor_user_id=current_user.id,
            reason=f"Transfer rejected: {payload.reason}",
        )

    transfer.status = TransferStatus.CANCELLED
    transfer.rejection_reason = payload.reason
    transfer.cancelled_at = datetime.now(timezone.utc)
    transfer.cancelled_by_user_id = current_user.id

    db.commit()
    db.refresh(transfer)
    return {"status": "success", "message": "Transfer rejected and stock returned to source branch"}