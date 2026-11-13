from __future__ import annotations

from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


class SalesSummary(BaseModel):
    from_date: str
    to_date: str
    total_orders: int
    total_sales: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    average_order_value: Decimal
    gross_margin_pct: Decimal


class SalesByTierRow(BaseModel):
    tier_name: str
    total_quantity: Decimal
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal


class ProfitPerProductRow(BaseModel):
    product_id: UUID
    product_name: str
    units_sold: Decimal
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    margin_pct: Decimal


class ProfitPerTierRow(BaseModel):
    tier_name: str
    units_sold: Decimal
    total_revenue: Decimal
    total_cogs: Decimal
    gross_profit: Decimal
    margin_pct: Decimal


class LowStockRow(BaseModel):
    product_id: UUID
    product_name: str
    sku: str
    current_stock: Decimal
    reorder_level: Decimal
    shortfall: Decimal


class StockAgingRow(BaseModel):
    product_id: UUID
    product_name: str
    sku: str
    current_stock: Decimal
    last_sold_at: Optional[str] = None
    days_since_last_sale: Optional[int] = None


class ReturnsRateRow(BaseModel):
    from_date: str
    to_date: str
    total_sales: Decimal
    total_returns: Decimal
    returns_rate_pct: Decimal


class WastageByReasonRow(BaseModel):
    reason: str
    total_quantity: Decimal
    total_loss: Decimal


class ProfitAndLossResponse(BaseModel):
    from_date: str
    to_date: str
    revenue: Decimal
    cogs: Decimal
    gross_profit: Decimal
    gross_margin_pct: Decimal
    wastage_loss: Decimal
    repair_parts_cost: Decimal
    repair_labor_revenue: Decimal
    net_expenses: Decimal
    net_profit: Decimal
    net_margin_pct: Decimal


class RepairPnLRow(BaseModel):
    repair_number: str
    product_name: str
    status: str
    is_under_warranty: bool
    labor_cost: Decimal
    parts_cost: Decimal
    total_cost: Decimal
    amount_paid: Decimal
    profit: Decimal


class SupplierPayableRow(BaseModel):
    supplier_id: UUID
    supplier_name: str
    total_purchases: Decimal
    total_paid: Decimal
    balance_due: Decimal