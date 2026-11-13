"""
InventoryValuation — period-end snapshot per product per branch.

Populated by the accounting close job. Values are in money (Numeric(18,2))
for values and quantity (Numeric(18,6)) for quantities.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin

if TYPE_CHECKING:
    from app.models.accounting_period import AccountingPeriod
    from app.models.branch import Branch
    from app.models.product import Product


class InventoryValuation(Base, TenantMixin):
    __tablename__ = "inventory_valuations"
    __table_args__ = (
        UniqueConstraint(
            "accounting_period_id",
            "branch_id",
            "product_id",
            name="uq_inventory_valuation_period_branch_product",
        ),
    )

    accounting_period_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("accounting_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    opening_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    opening_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    purchases_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    purchases_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    cogs_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    cogs_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    closing_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    closing_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # Relationships
    accounting_period: Mapped["AccountingPeriod"] = relationship(
        "AccountingPeriod", foreign_keys=[accounting_period_id]
    )
    branch: Mapped["Branch"] = relationship("Branch", foreign_keys=[branch_id])
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])