from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin
from app.models.enums import SerialStatus


class SerialNumber(Base, TenantMixin):
    __tablename__ = "serial_numbers"
    __table_args__ = (
        UniqueConstraint("organization_id", "serial_number", name="uq_serials_org_serial"),
    )

    branch_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True
    )
    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    serial_number: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    imei_2: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    status: Mapped[SerialStatus] = mapped_column(
        SAEnum(SerialStatus, name="serial_status_enum"), nullable=False, default=SerialStatus.IN_STOCK
    )

    purchase_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("purchases.id", ondelete="SET NULL"), nullable=True
    )
    sale_item_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("sale_items.id", ondelete="SET NULL"), nullable=True
    )

    cost_price: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    warranty_start_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    warranty_end_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)