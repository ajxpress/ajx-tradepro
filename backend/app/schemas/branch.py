from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BranchCreate(BaseModel):
    organization_id: UUID = Field(
        ...,
        description="Target organization (tenant) for this branch. Super-admin only.",
    )
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=1, max_length=40)
    is_warehouse: bool = False
    address: str | None = None
    phone: str | None = None
    settings: Dict[str, Any] = Field(default_factory=dict)


class BranchUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    code: Optional[str] = Field(None, min_length=1, max_length=40)
    is_warehouse: Optional[bool] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    is_active: Optional[bool] = None
    settings: Optional[Dict[str, Any]] = None


class BranchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    name: str
    code: str
    is_warehouse: bool
    address: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool
    settings: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime