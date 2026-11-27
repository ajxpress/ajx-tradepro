from datetime import date, datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import Role


class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=200)
    full_name: str = Field(min_length=2, max_length=200)
    # Lowered from 8 to 4 to allow backend-generated 4-digit PINs
    password: str = Field(min_length=4, max_length=128)
    role: Role
    phone: str | None = None
    branch_id: UUID | None = None
    base_salary: float = 0.0
    employment_date: date  # Needs `from datetime import date` at the top
    job_title: str | None = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        v = v.strip().lower()
        if not all(c.isalnum() or c in "._-" for c in v):
            raise ValueError("Username can only contain letters, numbers, and . _ -")
        return v


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    email: str
    full_name: str
    role: Role
    phone: str | None
    branch_id: UUID | None
    is_active: bool
    requires_password_change: bool
    created_at: datetime
    is_platform_admin: bool
    impersonation: Optional[dict] = None

    # --- New org-level feature flags (set by /auth/me) ---
    barcode_mode: Optional[bool] = False
    business_type: Optional[str] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=200)
    phone: Optional[str] = None
    role: Optional[Role] = None
    branch_id: Optional[UUID] = None
    is_active: Optional[bool] = None
    is_platform_admin: Optional[bool] = None