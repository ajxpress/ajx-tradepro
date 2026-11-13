from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TenantMixin


class MpesaTransaction(Base, TenantMixin):
    """
    Tracks each M-Pesa STK push attempt. Mirrors the payment lifecycle:
    - PENDING: STK push sent, waiting for customer PIN
    - SUCCESS: Daraja confirmed payment, order paid, stock deducted
    - FAILED: Daraja returned non-zero result (customer had no money)
    - CANCELLED: Customer cancelled the prompt
    - RECONCILIATION_REQUIRED: Money came in but order state mismatch
    """
    __tablename__ = "mpesa_transactions"

    branch_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    order_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ---- Request details ----
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    account_reference: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    transaction_desc: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    merchant_request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    checkout_request_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)

    # ---- Result ----
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="PENDING", index=True
    )
    result_code: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    result_desc: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    mpesa_receipt_number: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True, index=True
    )
    transaction_date: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    raw_callback: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ---- Actor ----
    initiated_by_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )