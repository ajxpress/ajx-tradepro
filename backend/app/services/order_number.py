"""
Order Number Generator — creates sequential codes like ORD-20261101-0042.

Order codes are generated only when the order transitions to PENDING_PAYMENT.
"""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.order import Order


class OrderNumberService:
    @staticmethod
    def next_order_code(db: Session, organization_id: UUID) -> str:
        """
        Generate the next order code for the organization, e.g. "ORD-20261101-0042".
        Uses today's date + a per-day sequential counter.
        """
        today = datetime.utcnow().date()
        prefix = f"ORD-{today.strftime('%Y%m%d')}-"

        count = db.execute(
            select(func.count(Order.id)).where(
                Order.organization_id == organization_id,
                Order.order_code.like(f"{prefix}%")
            )
        ).scalar() or 0

        return f"{prefix}{count + 1:04d}"