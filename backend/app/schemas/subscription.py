from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class SubscriptionStatusResponse(BaseModel):
    organization_status: str  # ACTIVE / SUSPENDED / TRIAL
    is_locked: bool
    days_until_lockout: Optional[int] = None
    grace_period_ends_at: Optional[str] = None
    unpaid_invoice_id: Optional[UUID] = None
    unpaid_amount: Optional[Decimal] = None


class InvoiceResponse(BaseModel):
    id: UUID
    invoice_number: str
    period_start: datetime
    period_end: datetime
    due_date: datetime
    amount: Decimal
    currency: str
    status: str
    paid_at: Optional[datetime] = None
    payment_reference: Optional[str] = None
    mpesa_receipt: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PayInvoiceRequest(BaseModel):
    phone_number: str = Field(..., description="M-Pesa phone number, e.g. 254712345678")
    idempotency_key: str


class PayInvoiceResponse(BaseModel):
    invoice_id: UUID
    status: str
    message: str


class UnlockRequestCreate(BaseModel):
    reason: str


class UnlockRequestResponse(BaseModel):
    id: UUID
    organization_id: UUID
    reason: str
    status: str
    requested_at: datetime

    model_config = ConfigDict(from_attributes=True)