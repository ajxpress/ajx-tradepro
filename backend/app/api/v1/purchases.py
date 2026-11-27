from datetime import date
from decimal import Decimal  # <-- ADD
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, Query  # <-- ADD Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.enums import PurchaseStatus, Role
from app.models.product import Product
from app.models.purchase import Purchase, PurchaseItem
from app.models.supplier import Supplier
from app.models.user import User
from app.schemas.purchase import (
    PurchaseCreate,
    PurchaseResponse,
)
from app.services.audit import log_audit
from app.services.costing import CostingService
from app.services.stock import StockService

router = APIRouter(prefix="/purchases", tags=["purchases"])


@router.post("", response_model=PurchaseResponse, status_code=status.HTTP_201_CREATED)
def create_purchase(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    purchase_in: PurchaseCreate,
) -> PurchaseResponse:
    """Create a DRAFT purchase order."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Validate branch belongs to org
    branch = db.get(Branch, purchase_in.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    # Validate supplier
    supplier = db.get(Supplier, purchase_in.supplier_id)
    if not supplier or supplier.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Supplier not found")

    # Generate a simple purchase number
    count = db.query(Purchase).filter(
        Purchase.organization_id == current_user.organization_id
    ).count()
    purchase_number = f"PO-{date.today().strftime('%Y%m%d')}-{count + 1:04d}"

    db_purchase = Purchase(
        organization_id=current_user.organization_id,
        branch_id=purchase_in.branch_id,
        supplier_id=purchase_in.supplier_id,
        purchase_number=purchase_number,
        purchase_date=purchase_in.purchase_date,
        status=PurchaseStatus.DRAFT,
        notes=purchase_in.notes,
    )
    db.add(db_purchase)
    db.flush()

    subtotal = Decimal("0")
    for item in purchase_in.items:
        product = db.get(Product, item.product_id)
        if not product or product.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")

        base_units = item.quantity_buying_units * item.units_per_buying_unit
        cost_per_base = item.unit_cost_per_buying_unit / item.units_per_buying_unit
        line_total = item.quantity_buying_units * item.unit_cost_per_buying_unit

        db_item = PurchaseItem(
            organization_id=current_user.organization_id,
            purchase_id=db_purchase.id,
            product_id=item.product_id,
            buying_unit_name=item.buying_unit_name or product.buying_unit_name,
            units_per_buying_unit=item.units_per_buying_unit,
            quantity_buying_units=item.quantity_buying_units,
            unit_cost_per_buying_unit=item.unit_cost_per_buying_unit,
            base_units_received=base_units,
            cost_per_base_unit=cost_per_base,
            line_total=line_total,
        )
        db.add(db_item)
        subtotal += line_total

    db_purchase.subtotal = subtotal
    db_purchase.total_amount = subtotal

    log_audit(
        db,
        action=AuditAction.CREATE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="Purchase",
        entity_id=str(db_purchase.id),
        description=f"Purchase {db_purchase.purchase_number or db_purchase.id} from supplier — KES {db_purchase.total_amount}",
    )

    db.commit()
    db.refresh(db_purchase)
    return db_purchase


@router.post("/{purchase_id}/receive", response_model=PurchaseResponse)
def receive_purchase(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    purchase_id: UUID,
) -> PurchaseResponse:
    """
    Finalize a DRAFT purchase. 
    Triggers Weighted Average Cost update + StockService ledger entries.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    purchase = db.execute(
        select(Purchase).where(
            Purchase.id == purchase_id,
            Purchase.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()

    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")

    if purchase.status != PurchaseStatus.DRAFT:
        raise HTTPException(status_code=400, detail=f"Purchase is already {purchase.status}")

    # Fire the StockService + CostingService
    for item in purchase.items:
        # 1. Update Weighted Average Cost on the product
        CostingService.update_cost_on_grn(
            db=db,
            product_id=item.product_id,
            qty_received=item.base_units_received,
            unit_cost_per_base=item.cost_per_base_unit,
        )

        # 2. Write the ledger entry
        StockService.record_grn(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=purchase.branch_id,
            product_id=item.product_id,
            quantity=item.base_units_received,
            cost_per_base_unit=item.cost_per_base_unit,
            purchase_id=purchase.id,
            actor_user_id=current_user.id,
        )

    purchase.status = PurchaseStatus.RECEIVED
    purchase.received_by_user_id = current_user.id

    db.commit()
    db.refresh(purchase)
    return purchase


@router.get("", response_model=List[PurchaseResponse])
def list_purchases(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> List[PurchaseResponse]:
    """List all purchase orders for the organization."""
    stmt = (
        select(Purchase)
        .where(Purchase.organization_id == current_user.organization_id)
        .order_by(Purchase.created_at.desc())
    )
    return db.execute(stmt).scalars().all()


@router.get("/{purchase_id}", response_model=PurchaseResponse)
def get_purchase(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    purchase_id: UUID,
) -> PurchaseResponse:
    purchase = db.execute(
        select(Purchase).where(
            Purchase.id == purchase_id,
            Purchase.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    return purchase

@router.post("/{purchase_id}/pay", response_model=PurchaseResponse)
def pay_purchase(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    purchase_id: UUID,
    amount: Decimal = Query(..., gt=0, description="Amount to pay (KES)"),
) -> PurchaseResponse:
    """
    Record a payment to the supplier for a RECEIVED purchase order.
    Can be called multiple times to make partial payments.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    purchase = db.execute(
        select(Purchase).where(
            Purchase.id == purchase_id,
            Purchase.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")

    if purchase.status != PurchaseStatus.RECEIVED:
        raise HTTPException(status_code=400, detail="Can only pay RECEIVED purchases")

    remaining = purchase.total_amount - purchase.amount_paid
    if amount > remaining:
        raise HTTPException(
            status_code=400,
            detail=f"Amount {amount} exceeds outstanding balance {remaining}",
        )

    purchase.amount_paid = purchase.amount_paid + amount
    db.commit()
    db.refresh(purchase)
    return purchase