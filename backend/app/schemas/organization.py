from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import BusinessType, CostMethod, OrganizationStatus


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9-]*[a-z0-9]$")
    business_type: BusinessType = BusinessType.GENERAL_RETAIL
    cost_method: CostMethod = CostMethod.WEIGHTED_AVERAGE
    default_warranty_days: int = 0
    phone: str | None = None
    email: EmailStr | None = None
    tax_pin: str | None = None


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    slug: str
    business_type: BusinessType
    cost_method: CostMethod
    status: OrganizationStatus
    default_warranty_days: int
    phone: str | None
    email: EmailStr | None
    tax_pin: str | None
    settings: dict = Field(default_factory=dict)  # <-- ADD THIS
    created_at: datetime