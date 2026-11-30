from typing import Any, Optional
from uuid import UUID

from sqlalchemy import Enum as SAEnum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

import enum


class AuditAction(str, enum.Enum):
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    LOGIN_FAILED = "LOGIN_FAILED"
    BRANCH_SWITCHED = "BRANCH_SWITCHED"
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    VOID = "VOID"
    DISCOUNT = "DISCOUNT"
    PRICE_OVERRIDE = "PRICE_OVERRIDE"
    STOCK_ADJUSTMENT = "STOCK_ADJUSTMENT"
    WASTAGE = "WASTAGE"
    REFUND = "REFUND"
    SUBSCRIPTION_UNLOCK = "SUBSCRIPTION_UNLOCK"
    RECONCILIATION_ALERT = "RECONCILIATION_ALERT"

    # ---- Phase 4C: cash handling ----
    CASHIER_SHIFT_FORCE_CLOSE = "CASHIER_SHIFT_FORCE_CLOSE"
    CASHIER_SHIFT_RECONCILE = "CASHIER_SHIFT_RECONCILE"
    CASHIER_SHIFT_APPROVE = "CASHIER_SHIFT_APPROVE"
    CASHIER_TRANSFER_CREATE = "CASHIER_TRANSFER_CREATE"
    CASHIER_TRANSFER_CONFIRM = "CASHIER_TRANSFER_CONFIRM"
    CASHIER_TRANSFER_CANCEL = "CASHIER_TRANSFER_CANCEL"
    CASH_ADJUSTMENT_CREATE = "CASH_ADJUSTMENT_CREATE"


class AuditLog(Base):
    __tablename__ = "audit_logs"

    organization_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_user_id: Mapped[Optional[UUID]] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[AuditAction] = mapped_column(SAEnum(AuditAction, name="audit_action_enum"), nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    before: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    after: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)