from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import TransferStatus


class StockTransferItemCreate(BaseModel):
    product_id: UUID
    base_unit_quantity: Decimal = Field(..., gt=0)


class StockTransferCreate(BaseModel):
    from_branch_id: UUID
    to_branch_id: UUID
    notes: Optional[str] = None
    items: List[StockTransferItemCreate]


class StockTransferItemResponse(BaseModel):
    id: UUID
    product_id: UUID
    base_unit_quantity: Decimal

    model_config = ConfigDict(from_attributes=True)


class StockTransferResponse(BaseModel):
    id: UUID
    organization_id: UUID
    from_branch_id: UUID
    to_branch_id: UUID
    transfer_number: str
    status: TransferStatus
    dispatched_at: Optional[datetime] = None
    received_at: Optional[datetime] = None
    notes: Optional[str] = None
    items: List[StockTransferItemResponse] = []

    model_config = ConfigDict(from_attributes=True)