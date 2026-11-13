"""
Repair and RepairPart models.

A Repair tracks a customer device brought in for service. RepairPart records
parts consumed from inventory — each part consumption MUST go through
StockService.record_repair_parts() in Phase 1C, which writes to
inventory_movements.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import RepairStatus

if TYPE_CHECKING:
    from app.models.branch import Branch
    from app.models.customer import Customer
    from app.models.product import Product
    from app.models.serial_number import SerialNumber
    from app.models.user import User


class Repair(Base, TenantMixin):
    __tablename__ = "repairs"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    repair_number: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    customer_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("customers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("serial_numbers.id", ondelete="SET NULL"),
        nullable=True,
    )
    reported_issue: Mapped[str] = mapped_column(Text, nullable=False)
    diagnosis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[RepairStatus] = mapped_column(
        Enum(RepairStatus, name="repair_status_enum"),
        nullable=False,
        default=RepairStatus.RECEIVED,
        index=True,
    )
    is_under_warranty: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    assigned_to_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    promised_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    labor_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    parts_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    total_cost: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    parts: Mapped[List["RepairPart"]] = relationship(
        "RepairPart",
        back_populates="repair",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    branch: Mapped["Branch"] = relationship("Branch", foreign_keys=[branch_id])
    customer: Mapped[Optional["Customer"]] = relationship(
        "Customer", foreign_keys=[customer_id]
    )
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    serial_number: Mapped[Optional["SerialNumber"]] = relationship(
        "SerialNumber", foreign_keys=[serial_number_id]
    )
    assigned_to: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[assigned_to_user_id]
    )


class RepairPart(Base, TenantMixin):
    __tablename__ = "repair_parts"

    repair_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("repairs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("serial_numbers.id", ondelete="SET NULL"),
        nullable=True,
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    # Relationships
    repair: Mapped["Repair"] = relationship("Repair", back_populates="parts")
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    serial_number: Mapped[Optional["SerialNumber"]] = relationship(
        "SerialNumber", foreign_keys=[serial_number_id]
    )