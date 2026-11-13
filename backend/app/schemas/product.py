from __future__ import annotations

from decimal import Decimal
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict, field_validator

from app.models.enums import UnitOfMeasure


# -----------------------------------------------------------------------------
# Product Price Tiers
# -----------------------------------------------------------------------------
class ProductQuantityPriceTierBase(BaseModel):
    price_type: Literal["RETAIL", "WHOLESALE"]
    minimum_quantity: Decimal = Field(..., gt=0)
    unit_price: Decimal = Field(..., ge=0)


class ProductQuantityPriceTierCreate(ProductQuantityPriceTierBase):
    id: Optional[UUID] = None


class ProductQuantityPriceTierResponse(ProductQuantityPriceTierBase):
    id: UUID
    price_tier_id: UUID

    model_config = ConfigDict(from_attributes=True)


class ProductPriceTierBase(BaseModel):
    tier_name: str = Field(..., max_length=60)
    base_unit_quantity: Decimal = Field(..., gt=0)
    price: Decimal = Field(..., ge=0)
    wholesale_price: Optional[Decimal] = Field(None, ge=0)
    is_default: bool = False
    sort_order: int = 0
    quantity_price_tiers: List[ProductQuantityPriceTierCreate] = Field(default_factory=list)


class ProductPriceTierCreate(ProductPriceTierBase):
    pass


class ProductPriceTierResponse(ProductPriceTierBase):
    id: UUID
    product_id: UUID
    quantity_price_tiers: List[ProductQuantityPriceTierResponse] = Field(default_factory=list)
    
    model_config = ConfigDict(from_attributes=True)


# -----------------------------------------------------------------------------
# Products
# -----------------------------------------------------------------------------
class ProductBase(BaseModel):
    name: str = Field(..., max_length=200)
    sku: str = Field(..., max_length=80)
    category_id: Optional[UUID] = None
    brand: Optional[str] = Field(None, max_length=120)
    model: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    
    base_unit: UnitOfMeasure
    quantity_precision: int = Field(0, ge=0, le=6)
    buying_unit_name: Optional[str] = Field(None, max_length=60)
    units_per_buying_unit: Decimal = Field(..., gt=0)
    buying_cost_per_unit: Decimal = Field(..., ge=0)
    
    is_serialized: bool = False
    warranty_period_days: int = Field(0, ge=0)
    tax_rate: Decimal = Field(Decimal("0.0000"), ge=0, le=1)
    reorder_level: Decimal = Field(Decimal("0"), ge=0)
    minimum_wholesale_quantity: Optional[Decimal] = Field(None, gt=0)
    
    @field_validator("quantity_precision")
    @classmethod
    def check_precision(cls, v: int, info):
        # If selling by the piece (PCS), precision should ideally be 0.
        # But we allow the user to set it. Just a placeholder for future validation.
        return v


class ProductCreate(ProductBase):
    # When creating a product, the user can optionally pass the initial tiers and opening stock
    price_tiers: List[ProductPriceTierCreate] = []
    
    opening_stock_quantity: Optional[Decimal] = Field(None, ge=0)
    opening_stock_branch_id: Optional[UUID] = None


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    category_id: Optional[UUID] = None
    brand: Optional[str] = Field(None, max_length=120)
    model: Optional[str] = Field(None, max_length=120)
    description: Optional[str] = None
    
    base_unit: Optional[UnitOfMeasure] = None
    quantity_precision: Optional[int] = Field(None, ge=0, le=6)
    buying_unit_name: Optional[str] = Field(None, max_length=60)
    units_per_buying_unit: Optional[Decimal] = Field(None, gt=0)
    buying_cost_per_unit: Optional[Decimal] = Field(None, ge=0)
    
    is_serialized: Optional[bool] = None
    warranty_period_days: Optional[int] = Field(None, ge=0)
    tax_rate: Optional[Decimal] = Field(None, ge=0, le=1)
    reorder_level: Optional[Decimal] = Field(None, ge=0)
    minimum_wholesale_quantity: Optional[Decimal] = Field(None, gt=0)
    price_tiers: Optional[List[ProductPriceTierCreate]] = None
    
    is_active: Optional[bool] = None


class ProductResponse(ProductBase):
    id: UUID
    organization_id: UUID
    stock_quantity_base_units: Decimal
    is_active: bool
    version: int
    
    # Nested tier list
    price_tiers: List[ProductPriceTierResponse] = []

    model_config = ConfigDict(from_attributes=True)