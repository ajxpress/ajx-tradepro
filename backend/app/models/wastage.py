"""
WastageLog model — records loss of inventory (damage, expiry, theft, etc.).

Every wastage row corresponds to one inventory_movements row with
movement_type=WASTAGE (written by StockService.record_wastage). Cost is
snapshotted at event time so later cost changes don't rewrite history.
"""
from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import WastageReason

if TYPE_CHECKING:
    from app.models.branch import Branch
    from app.models.product import Product
    from app.models.serial_number import SerialNumber
    from app.models.user import User


class WastageLog(Base, TenantMixin):
    __tablename__ = "wastage_logs"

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
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("serial_numbers.id", ondelete="SET NULL"),
        nullable=True,
    )
    base_unit_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    cost_per_base_unit_snapshot: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False
    )
    financial_loss: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    reason_category: Mapped[WastageReason] = mapped_column(
        Enum(WastageReason, name="wastage_reason_enum"),
        nullable=False,
        index=True,
    )
    reason_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approved_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approval_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="PENDING"
    )
    actor_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    branch: Mapped["Branch"] = relationship("Branch", foreign_keys=[branch_id])
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    serial_number: Mapped[Optional["SerialNumber"]] = relationship(
        "SerialNumber", foreign_keys=[serial_number_id]
    )
    approved_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[approved_by_user_id]
    )
    actor: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[actor_user_id]
    )