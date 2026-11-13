"""
StockService — the only class allowed to modify inventory.

All methods:
  1. Start a DB transaction.
  2. Lock the product row (SELECT ... FOR UPDATE) to prevent race conditions.
  3. Write inventory_movements ledger rows.
  4. Update the products.stock_quantity_base_units cache.
  5. Commit.

If anything fails, the transaction rolls back and NO partial state remains.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import MovementType, SerialStatus
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product
from app.models.serial_number import SerialNumber
from app.models.order import Order, SaleItem


class StockService:
    @staticmethod
    def _get_locked_product(db: Session, product_id: UUID) -> Product:
        """Fetch a product with a pessimistic row lock (FOR UPDATE)."""
        stmt = select(Product).where(Product.id == product_id).with_for_update()
        product = db.execute(stmt).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {product_id} not found")
        return product

    @staticmethod
    def _record_movement(
        db: Session,
        organization_id: UUID,
        branch_id: UUID,
        product: Product,
        movement_type: MovementType,
        qty_change: Decimal,
        cost_per_base_unit: Decimal,
        reference_type: Optional[str] = None,
        reference_id: Optional[UUID] = None,
        serial_number_id: Optional[UUID] = None,
        actor_user_id: Optional[UUID] = None,
        reason: Optional[str] = None,
    ) -> InventoryMovement:
        """
        Internal helper: writes the ledger row AND updates the product cache.
        Assumes the caller already holds a lock on the product row.
        """
        # 1. Write Ledger
        movement = InventoryMovement(
            organization_id=organization_id,
            branch_id=branch_id,
            product_id=product.id,
            movement_type=movement_type,
            base_qty_change=qty_change,
            cost_per_base_unit_at_event=cost_per_base_unit,
            reference_type=reference_type,
            reference_id=reference_id,
            serial_number_id=serial_number_id,
            actor_user_id=actor_user_id,
            reason=reason,
        )
        db.add(movement)

        # 2. Update Cache
        new_qty = product.stock_quantity_base_units + qty_change
        if new_qty < 0:
            raise ValueError(
                f"Insufficient stock for product {product.sku}. "
                f"Requested change: {qty_change}, current: {product.stock_quantity_base_units}"
            )
        
        product.stock_quantity_base_units = new_qty
        product.version += 1  # optimistic lock bump

        return movement

    # -----------------------------------------------------------------------
    # Public API Methods
    # -----------------------------------------------------------------------
    
    @classmethod
    def record_opening_stock(
        cls,
        db: Session,
        organization_id: UUID,
        branch_id: UUID,
        product_id: UUID,
        quantity: Decimal,
        cost_per_base_unit: Decimal,
        actor_user_id: Optional[UUID] = None,
    ) -> InventoryMovement:
        """Records initial stock when a product is first created."""
        product = cls._get_locked_product(db, product_id)
        return cls._record_movement(
            db=db,
            organization_id=organization_id,
            branch_id=branch_id,
            product=product,
            movement_type=MovementType.OPENING_STOCK,
            qty_change=quantity,
            cost_per_base_unit=cost_per_base_unit,
            actor_user_id=actor_user_id,
            reason="Initial opening stock",
        )

    @classmethod
    def record_grn(
        cls,
        db: Session,
        organization_id: UUID,
        branch_id: UUID,
        product_id: UUID,
        quantity: Decimal,
        cost_per_base_unit: Decimal,
        purchase_id: UUID,
        actor_user_id: Optional[UUID] = None,
    ) -> InventoryMovement:
        """Records stock received from a supplier (Goods Received Note)."""
        product = cls._get_locked_product(db, product_id)
        return cls._record_movement(
            db=db,
            organization_id=organization_id,
            branch_id=branch_id,
            product=product,
            movement_type=MovementType.GRN,
            qty_change=quantity, # Positive
            cost_per_base_unit=cost_per_base_unit,
            reference_type="Purchase",
            reference_id=purchase_id,
            actor_user_id=actor_user_id,
        )

    @classmethod
    def record_sale(
        cls,
        db: Session,
        organization_id: UUID,
        branch_id: UUID,
        order: "Order",
        sale_items: list["SaleItem"],
        actor_user_id: Optional[UUID] = None,
    ) -> list[InventoryMovement]:
        """
        Record a completed sale. Writes one SALE movement per line item.
        Assumes stock availability has already been validated.
        """
        movements = []
        for item in sale_items:
            product = cls._get_locked_product(db, item.product_id)
            movements.append(
                cls._record_movement(
                    db=db,
                    organization_id=organization_id,
                    branch_id=branch_id,
                    product=product,
                    movement_type=MovementType.SALE,
                    qty_change=-item.base_unit_quantity,
                    cost_per_base_unit=item.cost_per_base_unit_snapshot,
                    reference_type="Order",
                    reference_id=order.id,
                    serial_number_id=item.serial_number_id,
                    actor_user_id=actor_user_id,
                )
            )
        return movements