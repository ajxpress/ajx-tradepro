from __future__ import annotations

from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class OrganizationSettings(BaseModel):
    # Shop identity
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    tax_pin: Optional[str] = None
    
    # Financial defaults
    default_tax_rate: Decimal = Field(Decimal("0"), ge=0, le=1)
    currency: str = "KES"
    
    # Receipt branding
    receipt_header: Optional[str] = None
    receipt_footer: str = "Asante! Karibu tena."
    show_tax_pin: bool = True
    
    # M-Pesa
    mpesa_enabled: bool = False
    mpesa_consumer_key: Optional[str] = None
    mpesa_consumer_secret: Optional[str] = None
    mpesa_shortcode: Optional[str] = None
    mpesa_passkey: Optional[str] = None
    mpesa_env: str = "sandbox"
    mpesa_method: str = "TILL"
    mpesa_account_number: Optional[str] = None
    
    model_config = ConfigDict(extra="allow")


class OrganizationSettingsUpdate(BaseModel):
    # Shop identity
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    tax_pin: Optional[str] = None
    
    # Financial defaults
    default_tax_rate: Optional[Decimal] = Field(None, ge=0, le=1)
    currency: Optional[str] = None
    
    # Receipt branding
    receipt_header: Optional[str] = None
    receipt_footer: Optional[str] = None
    show_tax_pin: Optional[bool] = None
    
    # M-Pesa
    mpesa_enabled: Optional[bool] = None
    mpesa_consumer_key: Optional[str] = None
    mpesa_consumer_secret: Optional[str] = None
    mpesa_shortcode: Optional[str] = None
    mpesa_passkey: Optional[str] = None
    mpesa_env: Optional[str] = None
    mpesa_method: Optional[str] = None
    mpesa_account_number: Optional[str] = None


class OrganizationInfo(BaseModel):
    id: str
    name: str
    slug: str
    business_type: str
    settings: OrganizationSettings