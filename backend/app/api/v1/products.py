from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api import deps
from app.models.enums import Role
from app.models.organization import Organization
from app.models.product import Product
from app.models.product_barcode import ProductBarcode
from app.models.product_price_tier import ProductPriceTier
from app.models.product_quantity_price_tier import ProductQuantityPriceTier
from app.models.user import User
from app.schemas.product import (
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)
from app.services.stock import StockService

router = APIRouter(prefix="/products", tags=["products"])


def _load_product(db: Session, product_id: UUID, org_id: UUID) -> Optional[Product]:
    return db.execute(
        select(Product)
        .where(Product.id == product_id, Product.organization_id == org_id)
        .options(
            selectinload(Product.price_tiers).selectinload(ProductPriceTier.quantity_price_tiers),
            selectinload(Product.barcodes),
        )
    ).scalar_one_or_none()


def _serialize_product(p: Product) -> dict:
    """Convert Product ORM to ProductResponse-compatible dict (with barcodes)."""
    return {
        **{c.name: getattr(p, c.name) for c in p.__table__.columns},
        "price_tiers": p.price_tiers,
        "barcodes": [
            {"id": b.id, "barcode": b.barcode, "is_primary": bool(b.is_primary)}
            for b in p.barcodes
        ],
    }


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_in: ProductCreate,
) -> ProductResponse:
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    target_branch_id = product_in.branch_id or current_user.branch_id
    if current_user.role != Role.OWNER and target_branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot create products in another branch")

    # SKU uniqueness per branch
    existing = db.execute(
        select(Product).where(
            Product.organization_id == current_user.organization_id,
            Product.branch_id == target_branch_id,
            Product.sku == product_in.sku,
        )
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="SKU already exists in this branch")

    # --- Barcode mode enforcement ---
    org = db.get(Organization, current_user.organization_id)
    barcode_mode = bool((org.settings or {}).get("barcode_mode", False)) if org else False
    cleaned_barcodes = [b.strip() for b in (product_in.barcodes or []) if b.strip()]
    if barcode_mode and not cleaned_barcodes:
        raise HTTPException(
            status_code=400,
            detail="At least one barcode is required (this organization uses barcode mode)",
        )

    # Barcode uniqueness across organization
    if cleaned_barcodes:
        for bc in cleaned_barcodes:
            conflict = db.execute(
                select(ProductBarcode).where(
                    ProductBarcode.organization_id == current_user.organization_id,
                    ProductBarcode.barcode == bc,
                )
            ).scalar_one_or_none()
            if conflict:
                raise HTTPException(
                    status_code=400,
                    detail=f"Barcode '{bc}' is already in use by another product",
                )

    db_product = Product(
        organization_id=current_user.organization_id,
        branch_id=target_branch_id,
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
        minimum_wholesale_quantity=product_in.minimum_wholesale_quantity,
        stock_quantity_base_units=0,
    )
    db.add(db_product)
    db.flush()

    # Barcodes — first one is primary
    for idx, bc in enumerate(cleaned_barcodes):
        db.add(
            ProductBarcode(
                organization_id=current_user.organization_id,
                product_id=db_product.id,
                barcode=bc,
                is_primary=(idx == 0),
            )
        )

    # Price tiers
    if product_in.price_tiers:
        for tier in product_in.price_tiers:
            db_tier = ProductPriceTier(
                organization_id=current_user.organization_id,
                product_id=db_product.id,
                tier_name=tier.tier_name,
                base_unit_quantity=tier.base_unit_quantity,
                price=tier.price,
                wholesale_price=tier.wholesale_price if tier.wholesale_price is not None else tier.price,
                is_default=tier.is_default,
                sort_order=tier.sort_order,
            )
            db.add(db_tier)
            db.flush()
            for quantity_tier in tier.quantity_price_tiers:
                db.add(
                    ProductQuantityPriceTier(
                        organization_id=current_user.organization_id,
                        price_tier_id=db_tier.id,
                        price_type=quantity_tier.price_type,
                        minimum_quantity=quantity_tier.minimum_quantity,
                        unit_price=quantity_tier.unit_price,
                    )
                )

    # Opening stock
    if product_in.opening_stock_quantity and target_branch_id:
        cost_per_base = product_in.buying_cost_per_unit / product_in.units_per_buying_unit
        StockService.record_opening_stock(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=target_branch_id,
            product_id=db_product.id,
            quantity=product_in.opening_stock_quantity,
            cost_per_base_unit=cost_per_base,
            actor_user_id=current_user.id,
        )

    db.commit()

    loaded = _load_product(db, db_product.id, current_user.organization_id)
    return _serialize_product(loaded)


@router.get("", response_model=List[ProductResponse])
def read_products(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    skip: int = 0,
    limit: int = 100,
    include_inactive: bool = False,
) -> List[ProductResponse]:
    stmt = (
        select(Product)
        .where(Product.organization_id == current_user.organization_id)
        .options(
            selectinload(Product.price_tiers).selectinload(ProductPriceTier.quantity_price_tiers),
            selectinload(Product.barcodes),
        )
    )

    if current_user.role != Role.OWNER:
        stmt = stmt.where(Product.branch_id == current_user.branch_id)
    else:
        if current_user.branch_id is not None:
            stmt = stmt.where(Product.branch_id == current_user.branch_id)

    if not include_inactive:
        stmt = stmt.where(Product.is_active == True)

    stmt = stmt.offset(skip).limit(limit).order_by(Product.name)
    products = db.execute(stmt).scalars().all()
    return [_serialize_product(p) for p in products]


@router.get("/{product_id}", response_model=ProductResponse)
def read_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
):
    product = _load_product(db, product_id, current_user.organization_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if current_user.role != Role.OWNER and product.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Product belongs to another branch")
    return _serialize_product(product)


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
    product_in: ProductUpdate,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    product = _load_product(db, product_id, current_user.organization_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if current_user.role != Role.OWNER and product.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot edit product in another branch")

    update_data = product_in.model_dump(exclude_unset=True, exclude={"price_tiers", "barcodes"})
    for field, value in update_data.items():
        setattr(product, field, value)

    # Barcode replacement — with PRIMARY protection
    if product_in.barcodes is not None:
        cleaned_barcodes = [b.strip() for b in product_in.barcodes if b.strip()]

        # 1. Uniqueness check
        for bc in cleaned_barcodes:
            conflict = db.execute(
                select(ProductBarcode).where(
                    ProductBarcode.organization_id == current_user.organization_id,
                    ProductBarcode.barcode == bc,
                    ProductBarcode.product_id != product.id,
                )
            ).scalar_one_or_none()
            if conflict:
                raise HTTPException(400, f"Barcode '{bc}' is already in use by another product")

        # 2. Stock-based primary protection
        existing_primary = next((b for b in product.barcodes if b.is_primary), None)
        has_stock = float(product.stock_quantity_base_units) > 0
        new_primary_code = cleaned_barcodes[0] if cleaned_barcodes else None

        if existing_primary and has_stock:
            # If primary is being changed but old one is being kept as alternate, allow
            old_primary_kept_as_alt = existing_primary.barcode in cleaned_barcodes and \
                                       existing_primary.barcode != new_primary_code
            
            # If primary is being deleted entirely with stock existing
            primary_being_removed = existing_primary.barcode not in cleaned_barcodes
            
            if primary_being_removed and not old_primary_kept_as_alt:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Cannot remove the primary barcode '{existing_primary.barcode}' while "
                        f"{product.stock_quantity_base_units} {product.base_unit} is in stock. "
                        f"Either: keep it as an alternate, or set stock to 0 first."
                    ),
                )

        # 3. Delete existing, recreate with primary flag on first
        for old in list(product.barcodes):
            db.delete(old)
        db.flush()
        for idx, bc in enumerate(cleaned_barcodes):
            db.add(ProductBarcode(
                organization_id=current_user.organization_id,
                product_id=product.id,
                barcode=bc,
                is_primary=(idx == 0),
            ))

    # Price tiers (existing logic preserved)
    if product_in.price_tiers is not None:
        existing_tiers = {str(tier.id): tier for tier in product.price_tiers}
        retained_tier_ids = set()

        for tier_data in product_in.price_tiers:
            tier_fields = tier_data.model_dump(exclude={"id", "quantity_price_tiers"})
            if tier_data.id is not None:
                tier = existing_tiers.get(str(tier_data.id))
                if tier is None:
                    raise HTTPException(400, "Price tier does not belong to this product")
                retained_tier_ids.add(str(tier.id))
                for field, value in tier_fields.items():
                    setattr(tier, field, value)
                if tier.wholesale_price is None:
                    tier.wholesale_price = tier.price
            else:
                tier = ProductPriceTier(
                    organization_id=current_user.organization_id,
                    product_id=product.id,
                    wholesale_price=(
                        tier_fields["wholesale_price"]
                        if tier_fields["wholesale_price"] is not None
                        else tier_fields["price"]
                    ),
                    **tier_fields,
                )
                db.add(tier)
                db.flush()
                retained_tier_ids.add(str(tier.id))

            existing_quantity_tiers = {str(item.id): item for item in tier.quantity_price_tiers}
            retained_quantity_ids = set()
            for quantity_data in tier_data.quantity_price_tiers:
                quantity_fields = quantity_data.model_dump(exclude={"id"})
                if quantity_data.id is not None:
                    quantity_tier = existing_quantity_tiers.get(str(quantity_data.id))
                    if quantity_tier is None:
                        raise HTTPException(400, "Quantity price tier does not belong to this product tier")
                    for field, value in quantity_fields.items():
                        setattr(quantity_tier, field, value)
                else:
                    quantity_tier = ProductQuantityPriceTier(
                        organization_id=current_user.organization_id,
                        price_tier_id=tier.id,
                        **quantity_fields,
                    )
                    db.add(quantity_tier)
                    db.flush()
                retained_quantity_ids.add(str(quantity_tier.id))

            for quantity_id, quantity_tier in existing_quantity_tiers.items():
                if quantity_id not in retained_quantity_ids:
                    db.delete(quantity_tier)

        for tier_id, tier in existing_tiers.items():
            if tier_id not in retained_tier_ids:
                db.delete(tier)

    db.commit()
    loaded = _load_product(db, product.id, current_user.organization_id)
    return _serialize_product(loaded)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    product_id: UUID,
):
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    product = db.execute(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if current_user.role != Role.OWNER and product.branch_id != current_user.branch_id:
        raise HTTPException(status_code=403, detail="Cannot delete product in another branch")

    product.is_active = False
    db.commit()
    return None