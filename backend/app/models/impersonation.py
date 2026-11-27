from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class ImpersonationSession(Base, TenantMixin):
    """A platform admin's request to act as a specific tenant user.

    Lifecycle: PENDING → ACCEPTED → ENDED (or DECLINED / EXPIRED)

    `until_ended=True` means no automatic expiry — the session stays valid
    until the admin explicitly exits or the owner revokes it.
    """

    __tablename__ = "impersonation_sessions"

    # Who is impersonating
    platform_admin_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Who they are impersonating (a user inside the target org)
    target_user_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="PENDING", index=True
    )  # PENDING, ACCEPTED, DECLINED, EXPIRED, ENDED

    duration_hours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    until_ended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    declined_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    decline_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ended_by: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # admin, owner, expiry