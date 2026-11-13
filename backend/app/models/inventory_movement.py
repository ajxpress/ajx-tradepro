from decimal import Decimal
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import Enum as SAEnum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin
from app.models.enums import MovementType


class InventoryMovement(Base, TenantMixin):
    """
    Append-only ledger. Every stock change writes exactly one row here.
    products.stock_quantity_base_units is a CACHE derived from this table.
    NEVER update or delete rows — write compensating entries instead.
    """
    __tablename__ = "inventory_movements"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    movement_type: Mapped[MovementType] = mapped_column(
        SAEnum(MovementType, name="movement_type_enum"), nullable=False, index=True
    )
    # Signed base-unit change: + for in, - for out
    base_qty_change: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    # Cost per base unit at the moment of the movement (snapshot — never recalculated)
    cost_per_base_unit_at_event: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)

    # Reference to source document (order, purchase, wastage, transfer, etc.)
    reference_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    reference_id: Mapped[Optional[UUID]] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)

    # If serialized product
    serial_number_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("serial_numbers.id", ondelete="SET NULL"), nullable=True
    )

    # Actor + reason for audit
    actor_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)