from datetime import date as date_type
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from pydantic import BaseModel, Field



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
    # New (Phase A). Optional so older consumers don't break.
    returns_revenue_reduction: Decimal = Decimal("0")
    returns_cogs_reduction: Decimal = Decimal("0")
    repair_parts_cost: Decimal
    repair_labor_revenue: Decimal
    operating_expenses: Decimal  # <-- Added to match your report logic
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


# ---------------------------------------------------------------------------
# Stage B: Daily Financial Intelligence
# ---------------------------------------------------------------------------
class PaymentMethodSummary(BaseModel):
    method: str
    amount: Decimal
    count: int


class DailyFinancialSummary(BaseModel):
    # Kept for compatibility with existing single-day API consumers.
    # It is None when the request covers multiple days.
    #
    # NOTE: 'date_type' alias is used for the annotation because the field
    # name 'date' shadows 'datetime.date' during Pydantic class construction,
    # which caused the annotation to resolve to NoneType.
    date: Optional[date_type] = None

    # Date range represented by this report.
    from_date: Optional[date_type] = None
    to_date: Optional[date_type] = None

    total_revenue: Decimal = Decimal("0.00")
    gross_profit: Decimal = Decimal("0.00")

    # Tender breakdown
    cash_collected: Decimal = Decimal("0.00")
    mpesa_collected: Decimal = Decimal("0.00")
    card_collected: Decimal = Decimal("0.00")
    bank_collected: Decimal = Decimal("0.00")
    credit_issued: Decimal = Decimal("0.00")

    # Adjustments
    total_discounts: Decimal = Decimal("0.00")
    total_returns: Decimal = Decimal("0.00")
    total_expenses: Decimal = Decimal("0.00")

    # Cash reconciliation
    expected_cash_in_drawer: Decimal = Decimal("0.00")

    payment_methods: List[PaymentMethodSummary] = Field(default_factory=list)