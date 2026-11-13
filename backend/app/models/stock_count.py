"""
StockCount and StockCountLine — physical inventory counts.

Lifecycle:
  OPEN       -> lines being entered
  SUBMITTED  -> awaiting approval
  APPROVED   -> StockService.record_adjustment writes ADJUSTMENT ledger rows
                for each variance line
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin

if TYPE_CHECKING:
    from app.models.branch import Branch
    from app.models.product import Product
    from app.models.user import User


class StockCount(Base, TenantMixin):
    __tablename__ = "stock_counts"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    count_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="OPEN", index=True
    )
    started_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    lines: Mapped[List["StockCountLine"]] = relationship(
        "StockCountLine",
        back_populates="stock_count",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    branch: Mapped["Branch"] = relationship("Branch", foreign_keys=[branch_id])
    started_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[started_by_user_id]
    )
    approved_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[approved_by_user_id]
    )


class StockCountLine(Base, TenantMixin):
    __tablename__ = "stock_count_lines"

    stock_count_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stock_counts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    expected_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    counted_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    variance_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    variance_value: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # Relationships
    stock_count: Mapped["StockCount"] = relationship(
        "StockCount", back_populates="lines"
    )
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])