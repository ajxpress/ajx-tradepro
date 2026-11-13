from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class ExpenseCreate(BaseModel):
    branch_id: UUID
    category: str = Field(..., max_length=40)
    amount: Decimal = Field(..., gt=0)
    expense_date: date
    description: str = Field(..., max_length=255)
    payment_method: Optional[str] = Field(None, max_length=40)
    reference: Optional[str] = Field(None, max_length=120)
    notes: Optional[str] = None


class ExpenseResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    category: str
    amount: Decimal
    expense_date: date
    description: str
    payment_method: Optional[str]
    reference: Optional[str]
    notes: Optional[str]

    model_config = ConfigDict(from_attributes=True)