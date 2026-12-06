"""
Return and ReturnItem models.

A Return is a customer-initiated reversal of an Order. Each ReturnItem carries
a RestockAction that drives inventory behavior:
  - RESTOCK     -> StockService.record_return adds base units back to stock
  - QUARANTINE  -> stock held, not sellable
  - WRITE_OFF   -> StockService creates a WastageLog row
  - REPAIR      -> routed to repair workflow

refund_method reuses the existing payment_method_enum (create_type=False in
the migration).
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import PaymentMethod, RestockAction, ReturnStatus

if TYPE_CHECKING:
    from app.models.branch import Branch
    from app.models.customer import Customer
    from app.models.order import Order, SaleItem
    from app.models.serial_number import SerialNumber
    from app.models.user import User


class Return(Base, TenantMixin):
    __tablename__ = "returns"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    customer_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
    )
    return_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ReturnStatus] = mapped_column(
        Enum(ReturnStatus, name="return_status_enum"),
        nullable=False,
        default=ReturnStatus.REQUESTED,
        index=True,
    )
    refund_method: Mapped[Optional[PaymentMethod]] = mapped_column(
        Enum(PaymentMethod, name="payment_method_enum", create_type=False),
        nullable=True,
    )
    refund_method_detail: Mapped[Optional[str]] = mapped_column(
        String(200),
        nullable=True,
    )
    refund_amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    processed_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    items: Mapped[List["ReturnItem"]] = relationship(
        "ReturnItem",
        back_populates="return_",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    branch: Mapped["Branch"] = relationship("Branch", foreign_keys=[branch_id])
    order: Mapped["Order"] = relationship("Order", foreign_keys=[order_id])
    customer: Mapped[Optional["Customer"]] = relationship(
        "Customer", foreign_keys=[customer_id]
    )
    processed_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[processed_by_user_id]
    )


class ReturnItem(Base, TenantMixin):
    __tablename__ = "return_items"

    return_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("returns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sale_item_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("sale_items.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    quantity_returned: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    refund_amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    restock_action: Mapped[RestockAction] = mapped_column(
        Enum(RestockAction, name="restock_action_enum"),
        nullable=False,
        default=RestockAction.RESTOCK,
    )
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("serial_numbers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    return_: Mapped["Return"] = relationship("Return", back_populates="items")
    sale_item: Mapped["SaleItem"] = relationship("SaleItem", foreign_keys=[sale_item_id])
    serial_number: Mapped[Optional["SerialNumber"]] = relationship(
        "SerialNumber", foreign_keys=[serial_number_id]
    )