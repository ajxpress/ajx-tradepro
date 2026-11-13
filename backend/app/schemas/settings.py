from __future__ import annotations

from decimal import Decimal
from typing import Dict, Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator


class DiscountPolicy(BaseModel):
    role_max_percent: Dict[str, Decimal] = Field(
        default_factory=lambda: {
            "CASHIER": Decimal("5"),
            "MANAGER": Decimal("30"),
            "OWNER": Decimal("100"),
        }
    )

    @field_validator("role_max_percent")
    @classmethod
    def validate_role_limits(cls, value: Dict[str, Decimal]) -> Dict[str, Decimal]:
        allowed_roles = {"CASHIER", "MANAGER", "OWNER"}
        if set(value) - allowed_roles:
            raise ValueError("Discount limits may only be set for CASHIER, MANAGER, and OWNER")
        if any(limit < 0 or limit > 100 for limit in value.values()):
            raise ValueError("Discount limits must be between 0 and 100 percent")
        return value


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
    discount_policy: DiscountPolicy = Field(default_factory=DiscountPolicy)
    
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
    discount_policy: Optional[DiscountPolicy] = None
    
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