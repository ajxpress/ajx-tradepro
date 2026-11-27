from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.user import User

router = APIRouter(prefix="/stock", tags=["stock"])


class BranchStockRow(BaseModel):
    product_id: str
    product_name: str
    sku: str
    base_unit: str
    quantity: str


class BranchStockResponse(BaseModel):
    branch_id: str
    branch_name: str
    products: list[BranchStockRow]


@router.get("/branch/{branch_id}", response_model=BranchStockResponse)
def get_branch_stock(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: UUID,
):
    """Current stock levels at a specific branch (sum of inventory movements)."""
    branch = db.get(Branch, branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(404, "Branch not found")

    # Sum of base_qty_change per product for this branch, only positive-balance products
    stmt = (
        select(
            InventoryMovement.product_id,
            func.sum(InventoryMovement.base_qty_change).label("qty"),
        )
        .where(
            InventoryMovement.organization_id == current_user.organization_id,
            InventoryMovement.branch_id == branch_id,
        )
        .group_by(InventoryMovement.product_id)
    )

    rows = db.execute(stmt).all()

    products = []
    for product_id, qty in rows:
        if qty is None or qty <= 0:
            continue
        product = db.get(Product, product_id)
        if not product or not product.is_active:
            continue
        products.append(
            BranchStockRow(
                product_id=str(product.id),
                product_name=product.name,
                sku=product.sku,
                base_unit=(
                    product.base_unit.value
                    if hasattr(product.base_unit, "value")
                    else str(product.base_unit)
                ),
                quantity=str(qty),
            )
        )

    # Sort by product name
    products.sort(key=lambda p: p.product_name.lower())

    return BranchStockResponse(
        branch_id=str(branch.id),
        branch_name=branch.name,
        products=products,
    )