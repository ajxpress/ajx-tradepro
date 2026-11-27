from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, Enum as SAEnum, ForeignKey, String, Integer
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.enums import Role


class User(Base, TenantMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(SAEnum(Role, name="role_enum"), nullable=False, default=Role.CASHIER)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    
    # Forces the user to change password on next login (e.g., after a PIN reset)
    requires_password_change: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # Optional branch scoping. Null = organization-wide (OWNER/MANAGER/ACCOUNTANT)
    branch_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True
    )

    organization = relationship("Organization", back_populates="users")
    # Incremented on password change to invalidate all existing JWTs
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")