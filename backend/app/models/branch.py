from typing import Optional

from sqlalchemy import Boolean, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin


class Branch(Base, TenantMixin):
    __tablename__ = "branches"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    is_warehouse: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    address: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # NEW: IANA timezone name for this branch's business-day boundaries
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Africa/Nairobi", server_default="Africa/Nairobi"
    )

    # JSONB settings for branch-specific configurations (e.g., receipt layout)
    settings: Mapped[dict] = mapped_column(
        JSONB, 
        nullable=False, 
        default=dict, 
        server_default='{}'
    )

    organization = relationship("Organization", back_populates="branches")