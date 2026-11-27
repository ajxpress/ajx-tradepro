from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import Boolean, Enum as SAEnum, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import UnitOfMeasure

if TYPE_CHECKING:
    from app.models.product_price_tier import ProductPriceTier
    from app.models.branch import Branch
    from app.models.product_barcode import ProductBarcode  # <--- NEW


class Product(Base, TenantMixin):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "sku", name="uq_products_org_branch_sku"),
    )

    # --- Branch Isolation ---
    branch_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), 
        ForeignKey("branches.id", ondelete="SET NULL"), 
        nullable=True, 
        index=True
    )

    # --- Basics ---
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sku: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    category_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("product_categories.id", ondelete="SET NULL"), nullable=True
    )
    brand: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    model: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # --- Base unit ---
    base_unit: Mapped[UnitOfMeasure] = mapped_column(
        SAEnum(UnitOfMeasure, name="unit_of_measure_enum"), nullable=False, default=UnitOfMeasure.PCS
    )
    quantity_precision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # --- Buying side ---
    buying_unit_name: Mapped[str] = mapped_column(String(60), nullable=False, default="Piece")
    units_per_buying_unit: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("1"))
    buying_cost_per_unit: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))

    # --- Flags ---
    is_serialized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    warranty_period_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False, default=Decimal("0.0000"))
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False, default=Decimal("0"))
    minimum_wholesale_quantity: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 6), nullable=True)

    # --- Stock cache ---
    stock_quantity_base_units: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False, default=Decimal("0")
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # --- Relationships ---
    branch: Mapped[Optional["Branch"]] = relationship("Branch")

    price_tiers: Mapped[List["ProductPriceTier"]] = relationship(
        "ProductPriceTier",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # --- NEW: Barcodes relationship ---
    barcodes: Mapped[List["ProductBarcode"]] = relationship(
        "ProductBarcode",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def cost_per_base_unit(self) -> Decimal:
        """Derived: cost of one base unit (piece, kg, m)."""
        if self.units_per_buying_unit and self.units_per_buying_unit > 0:
            return (self.buying_cost_per_unit / self.units_per_buying_unit).quantize(Decimal("0.000001"))
        return Decimal("0")