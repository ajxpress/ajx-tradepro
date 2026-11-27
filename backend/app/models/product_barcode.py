from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship  # <--- ADD relationship import

from app.models.base import Base, TenantMixin

if TYPE_CHECKING:
    from app.models.product import Product  # <--- NEW


class ProductBarcode(Base, TenantMixin):
    __tablename__ = "product_barcodes"
    __table_args__ = (
        UniqueConstraint("organization_id", "barcode", name="uq_barcodes_org_barcode"),
    )

    product_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    barcode: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # --- NEW: reverse relationship ---
    product: Mapped["Product"] = relationship("Product", back_populates="barcodes")