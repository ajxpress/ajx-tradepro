from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import OrderStatus, PaymentMethod


# -----------------------------------------------------------------------------
# Cart Items
# -----------------------------------------------------------------------------
class CartItemAdd(BaseModel):
    """Add an item to the cart. Send either product_id OR barcode."""
    product_id: Optional[UUID] = None
    barcode: Optional[str] = None
    tier_id: UUID
    quantity: Decimal = Field(..., gt=0)
    serial_number: Optional[str] = None  # For serialized products


class CartItemUpdate(BaseModel):
    """Adjust quantity or remove the item."""
    quantity: Optional[Decimal] = Field(None, gt=0)
    remove: bool = False


# -----------------------------------------------------------------------------
# Cart
# -----------------------------------------------------------------------------
class CartSession(BaseModel):
    """Cart container returned by POS endpoints."""
    cart_session_id: str
    items: List[dict] = []
    subtotal: Decimal = Decimal("0")
    total: Decimal = Decimal("0")


# -----------------------------------------------------------------------------
# Checkout
# -----------------------------------------------------------------------------
class CheckoutRequest(BaseModel):
    """Transition a cart into a PENDING_PAYMENT order."""
    cart_session_id: str
    customer_id: Optional[UUID] = None
    discount_total: Decimal = Field(Decimal("0"), ge=0)
    items: List[dict] = []  # <--- ADD THIS LINE


class CheckoutResponse(BaseModel):
    order_id: UUID = Field(validation_alias="id")
    order_code: str
    status: OrderStatus
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    total: Decimal
    total_cogs: Decimal
    gross_profit: Decimal

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


# -----------------------------------------------------------------------------
# Payment
# -----------------------------------------------------------------------------
class PaymentRequest(BaseModel):
    """Pay for an order. Cash is instant; M-Pesa requires callback."""
    method: PaymentMethod
    amount: Decimal = Field(..., gt=0)
    payment_reference: Optional[str] = None  # For M-Pesa: phone number, for cash: None
    idempotency_key: str  # Client-generated UUID to prevent duplicate charges


class PaymentResponse(BaseModel):
    payment_id: UUID
    status: str  # INITIATED / CONFIRMED / PENDING
    amount: Decimal
    change_given: Optional[Decimal] = None
    payment_reference: Optional[str] = None


# -----------------------------------------------------------------------------
# Receipt
# -----------------------------------------------------------------------------
class ReceiptLine(BaseModel):
    product_name: str
    tier_name: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    serial_number: Optional[str] = None
    warranty_until: Optional[date] = None


class ReceiptResponse(BaseModel):
    organization_name: str
    organization_phone: Optional[str] = None        # NEW
    organization_address: Optional[str] = None      # NEW
    organization_tax_pin: Optional[str] = None      # NEW
    branch_name: str
    cashier_name: str
    order_code: str
    created_at: datetime
    lines: List[ReceiptLine]
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    total: Decimal
    paid: Decimal
    change: Decimal
    payment_method: str
    payment_reference: Optional[str] = None         # NEW — for M-Pesa