from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=1, max_length=40)
    is_warehouse: bool = False
    address: str | None = None
    phone: str | None = None


class BranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    name: str
    code: str
    is_warehouse: bool
    address: str | None
    phone: str | None
    is_active: bool
    created_at: datetime