"""
AccountingPeriod — monthly/quarterly close marker.

Closing a period freezes the inventory_valuations snapshots and prevents
backdated entries from altering historical financial reports.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin

if TYPE_CHECKING:
    from app.models.user import User


class AccountingPeriod(Base, TenantMixin):
    __tablename__ = "accounting_periods"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "name", name="uq_accounting_periods_org_name"
        ),
    )

    name: Mapped[str] = mapped_column(String(80), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_closed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    closed_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    closed_by: Mapped[Optional["User"]] = relationship(
        "User", foreign_keys=[closed_by_user_id]
    )