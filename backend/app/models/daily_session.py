from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TenantMixin
from app.models.session_payment_channel import SessionPaymentChannel


class DailySession(Base, TenantMixin):
    """
    Represents a daily cash register session (Z-Report).

    Status values:
      OPEN        - active, accepting transactions
      CLOSED      - closed (manually or by the system)
    """
    __tablename__ = "daily_sessions"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="OPEN", index=True
    )

    # NEW: MANUAL | AUTO
    close_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="MANUAL", server_default="MANUAL"
    )

    # LEGACY single-channel field — kept for backward compatibility.
    # New sessions still mirror the CASH channel's opening here so old
    # reports/screens keep working. Authoritative value lives in
    # SessionPaymentChannel for CASH.
    opening_cash: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0")
    )

    # Opening metadata
    opened_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )

    # LEGACY single-channel close fields — mirrored from CASH channel on close
    # for backward compatibility with existing reports.
    expected_cash: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    actual_cash: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)
    variance: Mapped[Optional[Decimal]] = mapped_column(Numeric(18, 2), nullable=True)

    # Close metadata
    closed_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resumed_count: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationship
    channels: Mapped[list["SessionPaymentChannel"]] = relationship(
        "SessionPaymentChannel",
        back_populates=None,
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="SessionPaymentChannel.method, SessionPaymentChannel.detail_key",
    )