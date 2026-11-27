from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, model_validator


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------
class OpeningBalanceEntry(BaseModel):
    """One payment channel's opening balance."""
    method: str = Field(..., min_length=1, max_length=40,
                        description="PaymentMethod enum value, e.g. CASH, MPESA, CARD")
    detail: Optional[str] = Field(None, max_length=200,
                                  description="Provider detail: TILL, PAYBILL, POCHI, or free text")
    opening_balance: Decimal = Field(..., ge=0)


class OpenSessionRequest(BaseModel):
    branch_id: UUID

    # LEGACY: still accepted. If provided and 'channels' not given,
    # treated as a single CASH channel opening.
    opening_cash: Optional[Decimal] = Field(None, ge=0)

    # NEW: per-channel opening. If provided, opening_cash is ignored.
    channels: Optional[list[OpeningBalanceEntry]] = None

    open_with_zero_balances: bool = False

    @model_validator(mode="after")
    def _at_least_one_form(self) -> "OpenSessionRequest":
        if self.channels is None and self.opening_cash is None and not self.open_with_zero_balances:
            raise ValueError(
                "Provide 'channels', 'opening_cash', or set open_with_zero_balances=true"
            )
        return self


class ClosingBalanceEntry(BaseModel):
    method: str = Field(..., min_length=1, max_length=40)
    detail: Optional[str] = Field(None, max_length=200)
    actual_balance: Decimal = Field(..., ge=0)


class CloseSessionRequest(BaseModel):
    # LEGACY path — old clients only send actual_cash.
    actual_cash: Optional[Decimal] = Field(None, ge=0)

    # NEW path — per-channel closing counts.
    closing_channels: Optional[list[ClosingBalanceEntry]] = None

    notes: Optional[str] = None

    @model_validator(mode="after")
    def _at_least_one_form(self) -> "CloseSessionRequest":
        if self.actual_cash is None and self.closing_channels is None:
            raise ValueError("Provide 'closing_channels' or 'actual_cash'")
        return self


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------
class ChannelSummary(BaseModel):
    method: str
    detail: Optional[str]
    detail_key: str
    opening_balance: Decimal
    total_received: Decimal
    total_refunds: Decimal
    total_expenses: Decimal
    total_change_given: Decimal
    expected_balance: Decimal
    actual_balance: Optional[Decimal] = None
    variance: Optional[Decimal] = None
    model_config = ConfigDict(from_attributes=True)


class SessionChannelResponse(BaseModel):
    id: UUID
    method: str
    detail: Optional[str]
    detail_key: str
    opening_balance: Decimal
    expected_balance: Optional[Decimal]
    actual_balance: Optional[Decimal]
    variance: Optional[Decimal]
    model_config = ConfigDict(from_attributes=True)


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
    auto_closed_at: Optional[datetime] = None
    resumed_count: int = 0
    notes: Optional[str]
    channels: list[SessionChannelResponse] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class LiveSessionSummaryResponse(BaseModel):
    session_id: UUID
    session_date: date
    status: str
    channel_summaries: list[ChannelSummary]