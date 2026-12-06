
from __future__ import annotations

from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import PaymentMethod, RestockAction, ReturnStatus


class ReturnItemCreate(BaseModel):
    sale_item_id: UUID
    quantity_returned: Decimal = Field(..., gt=0)
    restock_action: RestockAction = RestockAction.RESTOCK


class ReturnCreate(BaseModel):
    order_id: UUID
    reason: str
    refund_method: Optional[PaymentMethod] = PaymentMethod.CASH
    refund_method_detail: Optional[str] = Field(
        default=None,
        max_length=200,
    )
    items: List[ReturnItemCreate] = Field(..., min_length=1)


class ReturnItemResponse(BaseModel):
    id: UUID
    sale_item_id: UUID
    quantity_returned: Decimal
    refund_amount: Decimal
    restock_action: RestockAction

    model_config = ConfigDict(from_attributes=True)


class ReturnResponse(BaseModel):
    id: UUID
    organization_id: UUID
    order_id: UUID
    return_number: str
    reason: str
    status: ReturnStatus
    refund_method: Optional[PaymentMethod]
    refund_method_detail: Optional[str] = None
    refund_amount: Decimal
    items: List[ReturnItemResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)
 