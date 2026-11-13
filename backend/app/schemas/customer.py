from __future__ import annotations
from datetime import datetime

from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class CustomerBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    tax_pin: Optional[str] = Field(None, max_length=40)
    is_business: bool = False
    credit_limit: Decimal = Field(Decimal("0"), ge=0)
    is_active: bool = True


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    tax_pin: Optional[str] = Field(None, max_length=40)
    is_business: Optional[bool] = None
    credit_limit: Optional[Decimal] = Field(None, ge=0)
    is_active: Optional[bool] = None


class CustomerResponse(CustomerBase):
    id: UUID
    organization_id: UUID
    store_credit_balance: Decimal
    
    model_config = ConfigDict(from_attributes=True)

class CustomerPaymentCreate(BaseModel):
    amount: Decimal = Field(..., gt=0)
    notes: Optional[str] = None


class CustomerPaymentResponse(BaseModel):
    customer_id: UUID
    amount_paid: Decimal
    new_balance: Decimal
    message: str


class CustomerStatementLine(BaseModel):
    date: datetime
    description: str
    debit: Decimal
    credit: Decimal
    balance: Decimal
    type: str


class CustomerStatementResponse(BaseModel):
    customer_id: UUID
    customer_name: str
    credit_limit: Decimal
    current_balance: Decimal
    lines: list[CustomerStatementLine]