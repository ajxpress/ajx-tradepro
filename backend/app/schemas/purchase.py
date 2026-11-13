from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import PurchaseStatus


# -----------------------------------------------------------------------------
# Purchase Items
# -----------------------------------------------------------------------------
class PurchaseItemBase(BaseModel):
    product_id: UUID
    buying_unit_name: Optional[str] = Field(None, max_length=60)
    units_per_buying_unit: Decimal = Field(..., gt=0)
    quantity_buying_units: Decimal = Field(..., gt=0)
    unit_cost_per_buying_unit: Decimal = Field(..., ge=0)


class PurchaseItemCreate(PurchaseItemBase):
    pass


class PurchaseItemResponse(PurchaseItemBase):
    id: UUID
    purchase_id: UUID
    base_units_received: Decimal
    cost_per_base_unit: Decimal
    line_total: Decimal

    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# Purchases
# -----------------------------------------------------------------------------
class PurchaseBase(BaseModel):
    supplier_id: UUID
    branch_id: UUID
    purchase_date: date
    notes: Optional[str] = None


class PurchaseCreate(PurchaseBase):
    items: List[PurchaseItemCreate] = []


class PurchaseResponse(PurchaseBase):
    id: UUID
    organization_id: UUID
    purchase_number: str
    status: PurchaseStatus
    subtotal: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    amount_paid: Decimal
    items: List[PurchaseItemResponse] = []

    model_config = ConfigDict(from_attributes=True)