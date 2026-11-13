from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import Role
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.user import User
from app.schemas.product import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.stock import StockService

# We use redirect_slashes=True just as a safety net for browsers/clients
router = APIRouter(prefix="/products", tags=["products"])

@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_in: ProductCreate,
) -> ProductResponse:
    """
    Create a new product.
    If opening stock is provided, it automatically writes an OPENING_STOCK 
    ledger movement via the StockService.
    """
    # 1. Check role (Owner/Manager only)
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # 2. Check SKU uniqueness within the organization
    existing = db.execute(
        select(Product).where(
            Product.organization_id == current_user.organization_id,
            Product.sku == product_in.sku
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="SKU already exists in this organization")

    # 3. Create the product instance
    db_product = Product(
        organization_id=current_user.organization_id,
        name=product_in.name,
        sku=product_in.sku,
        category_id=product_in.category_id,
        brand=product_in.brand,
        model=product_in.model,
        description=product_in.description,
        base_unit=product_in.base_unit,
        quantity_precision=product_in.quantity_precision,
        buying_unit_name=product_in.buying_unit_name,
        units_per_buying_unit=product_in.units_per_buying_unit,
        buying_cost_per_unit=product_in.buying_cost_per_unit,
        is_serialized=product_in.is_serialized,
        warranty_period_days=product_in.warranty_period_days,
        tax_rate=product_in.tax_rate,
        reorder_level=product_in.reorder_level,
        stock_quantity_base_units=0, # Will be updated by StockService if opening stock
    )
    db.add(db_product)
    db.flush() # Get the product ID

    # 4. Handle price tiers
    if product_in.price_tiers:
        for tier in product_in.price_tiers:
            db_tier = ProductPriceTier(
                organization_id=current_user.organization_id,
                product_id=db_product.id,
                tier_name=tier.tier_name,
                base_unit_quantity=tier.base_unit_quantity,
                price=tier.price,
                is_default=tier.is_default,
                sort_order=tier.sort_order
            )
            db.add(db_tier)

    # 5. Handle opening stock (Uses the StockService!)
    if product_in.opening_stock_quantity and product_in.opening_stock_branch_id:
        # Calculate cost per base unit from buying cost
        cost_per_base = product_in.buying_cost_per_unit / product_in.units_per_buying_unit
        
        StockService.record_opening_stock(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=product_in.opening_stock_branch_id,
            product_id=db_product.id,
            quantity=product_in.opening_stock_quantity,
            cost_per_base_unit=cost_per_base,
            actor_user_id=current_user.id
        )

    db.commit()
    db.refresh(db_product)
    return db_product


@router.get("", response_model=List[ProductResponse])
def read_products(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    skip: int = 0,
    limit: int = 100,
    include_inactive: bool = False,
) -> List[ProductResponse]:
    """
    List products for the current organization.
    """
    stmt = select(Product).where(Product.organization_id == current_user.organization_id)
    
    if not include_inactive:
        stmt = stmt.where(Product.is_active == True)
        
    stmt = stmt.offset(skip).limit(limit).order_by(Product.name)
    products = db.execute(stmt).scalars().all()
    return products


@router.get("/{product_id}", response_model=ProductResponse)
def read_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
) -> ProductResponse:
    """
    Get a single product by ID.
    """
    product = db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
    product_in: ProductUpdate,
) -> ProductResponse:
    """
    Update a product.
    Note: SKU and stock quantity are NOT updatable via this endpoint.
    Stock adjustments must go through the StockService.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    product = db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Update fields if provided
    update_data = product_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(product, field, value)

    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
):
    """
    Soft delete a product (sets is_active=False).
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    product = db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.is_active = False
    db.commit()
    return None