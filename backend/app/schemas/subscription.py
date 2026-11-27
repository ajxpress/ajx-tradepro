from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# ============================================================
# Plans
# ============================================================
class PlanCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    description: Optional[str] = None
    price: Decimal = Field(..., ge=0)
    duration_days: int = Field(30, ge=1, le=3650)


class PlanRead(PlanCreate):
    id: UUID
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Payments
# ============================================================
class PaymentRequestCreate(BaseModel):
    plan_id: UUID
    agreed_amount: Decimal = Field(..., ge=0)
    duration_days: Optional[int] = None
    payment_method: str = "MPESA"


class PaymentSubmitInput(BaseModel):
    amount_submitted: Decimal = Field(..., ge=0)
    payment_reference: str = Field(..., min_length=4, max_length=100)


class PaymentReviewInput(BaseModel):
    action: str = Field(..., pattern="^(approve|reject)$")
    review_message: Optional[str] = None


class SubscriptionPaymentRead(BaseModel):
    id: UUID
    organization_id: UUID
    subscription_id: Optional[UUID]
    plan_id: Optional[UUID]
    status: str
    expected_amount: Decimal
    amount_submitted: Optional[Decimal]
    duration_days: Optional[int]
    payment_method: str
    payment_reference: Optional[str]
    submitted_at: Optional[datetime]
    reviewed_at: Optional[datetime]
    review_message: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Subscriptions
# ============================================================
class SubscriptionRead(BaseModel):
    id: UUID
    organization_id: UUID
    plan_id: Optional[UUID]
    status: str
    is_trial: bool
    start_date: date
    expiry_date: date
    grace_period_days: int
    amount_paid: Decimal
    paid_at: Optional[datetime]

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Platform settings
# ============================================================
class PlatformSettingsRead(BaseModel):
    mpesa_method: str
    mpesa_display_name: str
    mpesa_number: Optional[str]
    mpesa_account_number: Optional[str]
    mpesa_instructions: Optional[str]
    payment_cancellation_hours: int

    model_config = ConfigDict(from_attributes=True)


class PlatformSettingsUpdate(BaseModel):
    mpesa_method: Optional[str] = None
    mpesa_display_name: Optional[str] = None
    mpesa_number: Optional[str] = None
    mpesa_account_number: Optional[str] = None
    mpesa_instructions: Optional[str] = None
    payment_cancellation_hours: Optional[int] = None


# ============================================================
# Tenant status (banner)
# ============================================================
class SubscriptionStatus(BaseModel):
    state: str  # TRIAL, ACTIVE, EXPIRING_SOON, GRACE, LOCKED, CANCELLED
    days_remaining: int
    expiry_date: Optional[date]
    is_operational: bool
    plan_name: Optional[str]
    pending_request: Optional[SubscriptionPaymentRead]