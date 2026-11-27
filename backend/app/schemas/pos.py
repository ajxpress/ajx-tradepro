from __future__ import annotations

from datetime import datetime, date
from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import OrderStatus, PaymentMethod, PriceType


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
class DiscountSpec(BaseModel):
    type: Literal["FIXED", "PERCENTAGE"]
    value: Decimal = Field(..., gt=0)


class CheckoutItemRequest(BaseModel):
    product_id: Optional[UUID] = None
    barcode: Optional[str] = None
    tier_id: UUID
    quantity: Decimal = Field(..., gt=0)
    serial_number: Optional[str] = None
    discount: Optional[DiscountSpec] = None
    price_type: Optional[PriceType] = None  # Per-line override


class CheckoutRequest(BaseModel):
    """Transition a cart into a PENDING_PAYMENT order."""
    cart_session_id: str
    customer_id: Optional[UUID] = None
    # Kept as fallback for older clients that don't send per-line price_type
    price_type: PriceType = PriceType.RETAIL
    order_discount: Optional[DiscountSpec] = None
    # Kept for older clients; it is validated and calculated server-side as a fixed discount.
    discount_total: Decimal = Field(Decimal("0"), ge=0)
    items: List[CheckoutItemRequest] = Field(default_factory=list)


class DiscountApprovalRequest(BaseModel):
    manager_email: str = Field(..., min_length=3, max_length=200)
    manager_password: str = Field(..., min_length=1, max_length=200)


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
    discount_approved_by_user_id: Optional[UUID] = None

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
    # NEW: payment channel detail (TILL / PAYBILL / POCHI etc.)
    # Used by Daily Sessions to reconcile per-channel expected balances.
    payment_method_detail: Optional[str] = Field(
        None,
        max_length=200,
        description="Provider/channel detail: TILL / PAYBILL / POCHI, etc.",
    )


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
    original_unit_price: Decimal
    final_unit_price: Decimal
    discount_amount: Decimal
    price_type: PriceType
    line_total: Decimal
    serial_number: Optional[str] = None
    warranty_until: Optional[date] = None


class ReceiptResponse(BaseModel):
    organization_name: str
    organization_phone: Optional[str] = None
    organization_address: Optional[str] = None
    organization_tax_pin: Optional[str] = None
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
    credit_charged: Decimal = Decimal("0.00")
    change: Decimal
    payment_method: str
    payment_reference: Optional[str] = None
    
    # Branch Receipt Settings
    header_text: Optional[str] = None
    footer_text: Optional[str] = None
    paper_size: Optional[str] = "80mm"
    show_tax_pin: bool = True
    show_cashier_name: bool = True