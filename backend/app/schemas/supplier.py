from __future__ import annotations

from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class SupplierBase(BaseModel):
    name: str = Field(..., max_length=200)
    contact_person: Optional[str] = Field(None, max_length=120)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    tax_pin: Optional[str] = Field(None, max_length=40)
    notes: Optional[str] = None
    is_active: bool = True


class SupplierCreate(SupplierBase):
    pass


class SupplierUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    contact_person: Optional[str] = Field(None, max_length=120)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=200)
    address: Optional[str] = None
    tax_pin: Optional[str] = Field(None, max_length=40)
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class SupplierResponse(SupplierBase):
    id: UUID
    organization_id: UUID

    model_config = ConfigDict(from_attributes=True)