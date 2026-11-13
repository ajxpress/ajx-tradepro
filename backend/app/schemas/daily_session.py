from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class OpenSessionRequest(BaseModel):
    branch_id: UUID
    opening_cash: Decimal = Field(..., ge=0)


class CloseSessionRequest(BaseModel):
    actual_cash: Decimal = Field(..., ge=0)
    notes: Optional[str] = None


class DailySessionResponse(BaseModel):
    id: UUID
    organization_id: UUID
    branch_id: UUID
    session_date: date
    status: str
    opening_cash: Decimal
    expected_cash: Optional[Decimal]
    actual_cash: Optional[Decimal]
    variance: Optional[Decimal]
    opened_at: datetime
    closed_at: Optional[datetime]
    notes: Optional[str]

    model_config = ConfigDict(from_attributes=True)