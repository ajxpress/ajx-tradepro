"""
InventoryReportService — Reporting and Reconciliation.

This service reads the ledger (inventory_movements) to provide:
1. Real-time stock checks.
2. Paginated movement history.
3. Nightly reconciliation (detects cache drift).
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional, Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.enums import MovementType
from app.models.inventory_movement import InventoryMovement
from app.models.product import Product


class InventoryReportService:
    @staticmethod
    def on_hand(db: Session, product_id: UUID) -> Decimal:
        """
        Calculate current stock directly from the ledger.
        This is the source of truth, though normally you'd read the product cache
        for speed. Useful for spot-checks.
        """
        stmt = select(func.sum(InventoryMovement.base_qty_change)).where(
            InventoryMovement.product_id == product_id
        )
        result = db.execute(stmt).scalar()
        return result or Decimal("0")

    @staticmethod
    def movement_history(
        db: Session,
        product_id: UUID,
        branch_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> Sequence[InventoryMovement]:
        """
        Fetch recent ledger history for a product.
        """
        stmt = (
            select(InventoryMovement)
            .where(InventoryMovement.product_id == product_id)
            .order_by(InventoryMovement.created_at.desc())
        )
        if branch_id:
            stmt = stmt.where(InventoryMovement.branch_id == branch_id)
        
        stmt = stmt.offset(skip).limit(limit)
        return db.execute(stmt).scalars().all()

    @staticmethod
    def reconcile_all(db: Session, organization_id: Optional[UUID] = None) -> list[dict]:
        """
        Compares the ledger sum against the product cache for every product.
        If they differ, it updates the cache and writes an audit log.
        
        Returns a list of drift reports (for the nightly cron job to print).
        """
        drifts = []

        # 1. Get all products (optionally scoped to one org)
        stmt = select(Product)
        if organization_id:
            stmt = stmt.where(Product.organization_id == organization_id)
        
        products = db.execute(stmt).scalars().all()

        for product in products:
            # 2. Sum the ledger
            ledger_qty = InventoryReportService.on_hand(db, product.id)
            
            # 3. Compare to cache
            cache_qty = product.stock_quantity_base_units

            if ledger_qty != cache_qty:
                drift = {
                    "product_id": str(product.id),
                    "sku": product.sku,
                    "cached": str(cache_qty),
                    "actual": str(ledger_qty),
                    "drift": str(ledger_qty - cache_qty)
                }
                drifts.append(drift)

                # 4. Fix the cache
                product.stock_quantity_base_units = ledger_qty
                product.version += 1

                # 5. Audit log (RECONCILIATION_ALERT)
                # Note: action is currently a generic enum. We'll log it as an ERROR/ALERT.
                log = AuditLog(
                    organization_id=product.organization_id,
                    action="RECONCILIATION_ALERT", # Will map to enum if needed
                    entity_type="Product",
                    entity_id=str(product.id),
                    reason=f"Stock cache drift corrected. Cached: {cache_qty}, Actual: {ledger_qty}",
                    before={"stock_quantity_base_units": str(cache_qty)},
                    after={"stock_quantity_base_units": str(ledger_qty)}
                )
                db.add(log)

        if drifts:
            db.commit()  # Commit the fixes if any drift was found
        else:
            db.rollback()  # No changes needed

        return drifts