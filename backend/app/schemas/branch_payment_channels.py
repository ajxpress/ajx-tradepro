from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class PaymentChannel(BaseModel):
    id: str = Field(..., description="Stable channel slug, e.g. 'ch_till01'")
    method: str = Field(..., description="PaymentMethod enum value, e.g. CASH / MPESA")
    detail: Optional[str] = Field(None, description="TILL / PAYBILL / POCHI / custom")
    display_name: str = Field(..., min_length=1, max_length=100)
    enabled: bool = True


class PaymentChannelListResponse(BaseModel):
    branch_id: str
    channels: list[PaymentChannel]


class ReplaceChannelsRequest(BaseModel):
    """Full replacement of the branch's channel list."""
    channels: list[PaymentChannel] = Field(..., min_length=1)


class UpdateChannelRequest(BaseModel):
    """Patch a single channel by id — all fields optional."""
    method: Optional[str] = None
    detail: Optional[str] = None
    display_name: Optional[str] = None
    enabled: Optional[bool] = None