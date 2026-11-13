from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import WastageReason


class WastageCreate(BaseModel):
    branch_id: UUID
    product_id: UUID
    base_unit_quantity: Decimal = Field(..., gt=0)
    reason_category: WastageReason
    reason_note: Optional[str] = None


class WastageResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    product_id: UUID
    product_name: str                 # <-- ADDED
    base_unit_quantity: Decimal
    cost_per_base_unit_snapshot: Decimal
    financial_loss: Decimal
    reason_category: WastageReason
    reason_note: Optional[str]
    approval_status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)