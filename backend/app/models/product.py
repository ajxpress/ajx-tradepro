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


class Product(Base, TenantMixin):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "sku", name="uq_products_org_sku"),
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

    # --- Base unit (how stock is stored: pieces, kg, litres, metres) ---
    base_unit: Mapped[UnitOfMeasure] = mapped_column(
        SAEnum(UnitOfMeasure, name="unit_of_measure_enum"), nullable=False, default=UnitOfMeasure.PCS
    )
    # Precision: how many decimals this product's quantity can have (0=pcs, 3=grams, etc.)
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

    # --- Stock cache (derived from inventory_movements; source of truth is the ledger) ---
    stock_quantity_base_units: Mapped[Decimal] = mapped_column(
        Numeric(18, 6), nullable=False, default=Decimal("0")
    )
    # Optimistic-lock version
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # --- Relationships ---
    price_tiers: Mapped[List["ProductPriceTier"]] = relationship(
        "ProductPriceTier",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",  # Auto-load tiers with every Product query
    )

    def cost_per_base_unit(self) -> Decimal:
        """Derived: cost of one base unit (piece, kg, m)."""
        if self.units_per_buying_unit and self.units_per_buying_unit > 0:
            return (self.buying_cost_per_unit / self.units_per_buying_unit).quantize(Decimal("0.000001"))
        return Decimal("0")