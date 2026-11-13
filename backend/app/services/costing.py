"""
CostingService — Weighted Average Cost calculation.

For Phase 1, we use the Weighted Average method:
  New Average Cost = ((Current Qty * Current Cost) + (New Qty * New Cost)) 
                     / (Current Qty + New Qty)

This is used during GRN (receiving) to update the product's cost, and
during a Sale to snapshot the cost for accurate P&L reporting.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.product import Product


class CostingService:
    @staticmethod
    def current_cost_per_base_unit(db: Session, product_id: UUID) -> Decimal:
        """
        Get the current weighted average cost per base unit.
        Falls back to the product's buying_cost_per_unit divided by units_per_buying_unit
        if stock is 0 (i.e., brand new product before any GRN).
        """
        product = db.execute(select(Product).where(Product.id == product_id)).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {product_id} not found")

        # If we have stock, the true cost is stored in the most recent movement snapshot,
        # but for speed we use the buying cost if stock is 0.
        if product.stock_quantity_base_units > 0 and product.buying_cost_per_unit > 0:
            # Fallback simple calc: if they haven't done a GRN yet, use the buying unit cost
            return (product.buying_cost_per_unit / product.units_per_buying_unit).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP
            )
            
        # If stock is 0, we return the baseline cost
        if product.units_per_buying_unit > 0:
            return (product.buying_cost_per_unit / product.units_per_buying_unit).quantize(
                Decimal("0.000001"), rounding=ROUND_HALF_UP
            )
        
        return Decimal("0.000000")

    @staticmethod
    def calculate_new_weighted_average(
        current_qty: Decimal,
        current_avg_cost: Decimal,
        incoming_qty: Decimal,
        incoming_unit_cost: Decimal,
    ) -> Decimal:
        """
        Core math for weighted average cost.
        """
        if incoming_qty <= 0:
            return current_avg_cost

        total_qty = current_qty + incoming_qty
        if total_qty <= 0:
            return incoming_unit_cost

        current_value = current_qty * current_avg_cost
        incoming_value = incoming_qty * incoming_unit_cost
        new_total_value = current_value + incoming_value

        new_avg_cost = new_total_value / total_qty
        
        # Round to 6 decimal places for precision
        return new_avg_cost.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

    @staticmethod
    def update_cost_on_grn(
        db: Session,
        product_id: UUID,
        qty_received: Decimal,
        unit_cost_per_base: Decimal,
    ) -> Decimal:
        """
        Called when stock is received (GRN). Updates the product's buying cost
        based on the new weighted average.
        Returns the new weighted average cost.
        """
        product = db.execute(select(Product).where(Product.id == product_id).with_for_update()).scalar_one_or_none()
        if not product:
            raise ValueError(f"Product {product_id} not found")

        # Get current average cost
        current_avg = CostingService.current_cost_per_base_unit(db, product_id)
        
        # Calculate new average
        new_avg = CostingService.calculate_new_weighted_average(
            current_qty=product.stock_quantity_base_units,
            current_avg_cost=current_avg,
            incoming_qty=qty_received,
            incoming_unit_cost=unit_cost_per_base,
        )

        # We update the product's buying_cost_per_unit so future calculations
        # (and the UI) reflect the new average.
        product.buying_cost_per_unit = (new_avg * product.units_per_buying_unit).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        
        return new_avg

    @staticmethod
    def snapshot_for_sale(
        db: Session, 
        product_id: UUID,
    ) -> Decimal:
        """
        Called at the exact moment of a sale to freeze the cost.
        This ensures that if the cost changes tomorrow, the profit on today's 
        sale is calculated using today's cost.
        """
        return CostingService.current_cost_per_base_unit(db, product_id)