from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin


class ProductQuantityPriceTier(Base, TenantMixin):
    __tablename__ = "product_quantity_price_tiers"
    __table_args__ = (
        UniqueConstraint(
            "price_tier_id", "price_type", "minimum_quantity",
            name="uq_product_quantity_price_tier_threshold",
        ),
        CheckConstraint("price_type IN ('RETAIL', 'WHOLESALE')", name="ck_quantity_price_type"),
        CheckConstraint("minimum_quantity > 0", name="ck_quantity_price_minimum_positive"),
        CheckConstraint("unit_price >= 0", name="ck_quantity_price_nonnegative"),
    )

    price_tier_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("product_price_tiers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    price_type: Mapped[str] = mapped_column(String(12), nullable=False)
    minimum_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    price_tier = relationship("ProductPriceTier", back_populates="quantity_price_tiers")