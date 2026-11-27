from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class UserPermission(Base, TenantMixin):
    """Explicit per-user permission override. Overrides org + system defaults."""
    __tablename__ = "user_permissions"
    __table_args__ = (
        UniqueConstraint("user_id", "permission", name="uq_user_permission_key"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    permission: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)


class OrganizationRolePermission(Base, TenantMixin):
    """Org-level role override. Overrides system defaults, beaten by user overrides."""
    __tablename__ = "organization_role_permissions"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "role", "permission",
            name="uq_org_role_permission_key",
        ),
    )

    role: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    permission: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)