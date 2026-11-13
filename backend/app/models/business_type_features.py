from sqlalchemy import Boolean, Enum as SAEnum, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import BusinessType


class BusinessTypeFeature(Base):
    """Config table: which features are enabled per business type.

    Read at runtime by deps + UI. Add a new vertical by inserting rows —
    no code changes required.
    """
    __tablename__ = "business_type_features"
    __table_args__ = (UniqueConstraint("business_type", "feature_key", name="uq_btf_type_key"),)

    business_type: Mapped[BusinessType] = mapped_column(
        SAEnum(BusinessType, name="business_type_enum"), nullable=False, index=True
    )
    feature_key: Mapped[str] = mapped_column(String(80), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)