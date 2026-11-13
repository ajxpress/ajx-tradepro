from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict

from app.models.enums import RepairStatus


class RepairPartAdd(BaseModel):
    product_id: UUID
    quantity: Decimal = Field(..., gt=0)


class RepairPartResponse(BaseModel):
    id: UUID
    product_id: UUID
    quantity: Decimal
    unit_cost: Decimal
    line_total: Decimal

    model_config = ConfigDict(from_attributes=True)


class RepairCreate(BaseModel):
    branch_id: UUID
    customer_id: Optional[UUID] = None
    product_id: UUID
    serial_number_id: Optional[UUID] = None
    reported_issue: str
    promised_at: Optional[datetime] = None
    notes: Optional[str] = None


class RepairUpdate(BaseModel):
    status: Optional[RepairStatus] = None
    diagnosis: Optional[str] = None
    assigned_to_user_id: Optional[UUID] = None
    labor_cost: Optional[Decimal] = Field(None, ge=0)


class RepairDeliverRequest(BaseModel):
    amount_paid: Decimal = Field(..., ge=0)


class RepairResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    repair_number: str
    customer_id: Optional[UUID]
    product_id: UUID
    serial_number_id: Optional[UUID]
    reported_issue: str
    diagnosis: Optional[str]
    status: RepairStatus
    is_under_warranty: bool
    labor_cost: Decimal
    parts_cost: Decimal
    total_cost: Decimal
    amount_paid: Decimal
    received_at: datetime
    promised_at: Optional[datetime]
    completed_at: Optional[datetime]
    delivered_at: Optional[datetime]
    parts: List[RepairPartResponse] = []

    model_config = ConfigDict(from_attributes=True)