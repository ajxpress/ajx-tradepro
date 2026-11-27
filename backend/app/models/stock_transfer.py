"""
StockTransfer and StockTransferItem — inter-branch stock movements.

Lifecycle:
  PENDING     -> created, no stock effect
  IN_TRANSIT  -> StockService.record_transfer dispatches: OUT at source
  RECEIVED    -> StockService.record_transfer receives: IN at dest
  CANCELLED   -> if never dispatched, no ledger effect
                 if rejected after dispatch, compensating TRANSFER_IN at source
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import TransferStatus

if TYPE_CHECKING:
    from app.models.branch import Branch
    from app.models.product import Product
    from app.models.serial_number import SerialNumber
    from app.models.user import User


class StockTransfer(Base, TenantMixin):
    __tablename__ = "stock_transfers"

    from_branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    to_branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    transfer_number: Mapped[str] = mapped_column(
        String(40), nullable=False, index=True
    )
    status: Mapped[TransferStatus] = mapped_column(
        Enum(TransferStatus, name="transfer_status_enum"),
        nullable=False,
        default=TransferStatus.PENDING,
        index=True,
    )
    created_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    received_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    received_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Cancellation (for PENDING transfers cancelled before dispatch, or
    # IN_TRANSIT transfers rejected by the receiver after dispatch)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    items: Mapped[List["StockTransferItem"]] = relationship(
        "StockTransferItem",
        back_populates="transfer",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    from_branch: Mapped["Branch"] = relationship(
        "Branch", foreign_keys=[from_branch_id]
    )
    to_branch: Mapped["Branch"] = relationship(
        "Branch", foreign_keys=[to_branch_id]
    )
    created_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[created_by_user_id]
    )
    received_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[received_by_user_id]
    )
    cancelled_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[cancelled_by_user_id]
    )


class StockTransferItem(Base, TenantMixin):
    __tablename__ = "stock_transfer_items"

    transfer_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("stock_transfers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    base_unit_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("serial_numbers.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    transfer: Mapped["StockTransfer"] = relationship(
        "StockTransfer", back_populates="items"
    )
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    serial_number: Mapped[Optional["SerialNumber"]] = relationship(
        "SerialNumber", foreign_keys=[serial_number_id]
    )