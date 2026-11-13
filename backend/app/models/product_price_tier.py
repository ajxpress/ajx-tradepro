from decimal import Decimal
from typing import TYPE_CHECKING, List, Optional
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin

if TYPE_CHECKING:
    from app.models.product_quantity_price_tier import ProductQuantityPriceTier
    from app.models.product import Product


class ProductPriceTier(Base, TenantMixin):
    __tablename__ = "product_price_tiers"
    __table_args__ = (
        UniqueConstraint("product_id", "tier_name", name="uq_price_tiers_product_name"),
    )

    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tier_name: Mapped[str] = mapped_column(String(60), nullable=False)  # "Piece", "Carton", "Half Kg"
    base_unit_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)  # e.g. 0.5 for half-kg
    price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    wholesale_price: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Relationships
    product: Mapped["Product"] = relationship("Product", back_populates="price_tiers")
    quantity_price_tiers: Mapped[List["ProductQuantityPriceTier"]] = relationship(
        "ProductQuantityPriceTier",
        back_populates="price_tier",
        cascade="all, delete-orphan",
        order_by="ProductQuantityPriceTier.minimum_quantity",
        lazy="selectin",
    )