from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Enum as SAEnum, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import BusinessType, CostMethod, OrganizationStatus


class Organization(Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    business_type: Mapped[BusinessType] = mapped_column(
        SAEnum(BusinessType, name="business_type_enum"), nullable=False, default=BusinessType.GENERAL_RETAIL
    )
    cost_method: Mapped[CostMethod] = mapped_column(
        SAEnum(CostMethod, name="cost_method_enum"), nullable=False, default=CostMethod.WEIGHTED_AVERAGE
    )
    status: Mapped[OrganizationStatus] = mapped_column(
        SAEnum(OrganizationStatus, name="organization_status_enum"),
        nullable=False,
        default=OrganizationStatus.TRIAL,
    )
    default_warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Contact
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    tax_pin: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)

    # Trial / subscription scaffolding (full billing engine ships Phase 8)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_period_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    settings: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))

    branches = relationship("Branch", back_populates="organization", cascade="all, delete-orphan")
    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")