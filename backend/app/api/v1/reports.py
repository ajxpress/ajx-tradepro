from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import MovementType, OrderStatus, Role, PaymentMethod, PaymentStatus
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, SaleItem
from app.models.product import Product
from app.models.product_category import ProductCategory
from app.models.returns import Return
from app.models.user import User
from app.models.wastage import WastageLog
from app.models.repair import Repair
from app.models.supplier import Supplier
from app.models.purchase import Purchase
from app.models.expense import Expense
from app.models.payment import Payment, PaymentAllocation
from app.models.daily_session import DailySession
from app.schemas.reports import (
    DailyFinancialSummary,
    LowStockRow,
    PaymentMethodSummary,
    ProfitAndLossResponse,
    ProfitPerProductRow,
    ProfitPerTierRow,
    RepairPnLRow,
    ReturnsRateRow,
    SalesByTierRow,
    SalesSummary,
    StockAgingRow,
    SupplierPayableRow,
    WastageByReasonRow,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _timestamp_range(column, from_date: date, to_date: date):
    start = datetime.combine(from_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return column >= start, column < end


def _comparison_range(from_date: date, to_date: date) -> tuple[date, date]:
    """
    Return the immediately-preceding period of the same length.

    Used for "vs previous period" comparisons.
      - If range is 2024-11-01 to 2024-11-30 (30 days), previous is 2024-10-02 to 2024-10-31.
      - If range is 2024-11-01 to 2024-11-30 (30 days) but last month has 31 days,
        previous still uses the same day-span, not calendar month length.

    This matches user intuition: "compare this 30-day window to the 30 days before it".
    For calendar presets (this_month vs last_month), the FRONTEND sends the exact
    previous date range so we get calendar-correct comparison, not span-correct.
    """
    span_days = (to_date - from_date).days + 1
    prev_to = from_date - timedelta(days=1)
    prev_from = prev_to - timedelta(days=span_days - 1)
    return prev_from, prev_to

def _check_reports_access(user: User):
    if user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")


def _resolve_branch_scope(user: User, requested_branch_id: Optional[UUID]) -> Optional[UUID]:
    """
    Determines which branch_id to filter by.
    - Owners can see the whole org (None) or a specific branch.
    - Managers/Accountants are locked to their active branch.
    """
    if user.role == Role.OWNER:
        # If the owner passes a specific branch, use it. Otherwise, return None (all branches).
        return requested_branch_id
    else:
        # Non-owners are strictly locked to their active branch.
        return user.branch_id


# -----------------------------------------------------------------------------
# Sales Reports
# -----------------------------------------------------------------------------
@router.get("/sales-summary", response_model=SalesSummary)
def sales_summary(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> SalesSummary:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
    ]
    if target_branch_id:
        filters.append(Order.branch_id == target_branch_id)

    row = db.execute(
        select(
            func.count(Order.id).label("total_orders"),
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("total_sales"),
            func.coalesce(func.sum(Order.total_cogs), 0).label("total_cogs"),
            func.coalesce(func.sum(Order.gross_profit), 0).label("gross_profit"),
        ).where(and_(*filters))
    ).one()

    total_sales = Decimal(row.total_sales or 0)
    total_cogs = Decimal(row.total_cogs or 0)
    gross_profit = Decimal(row.gross_profit or 0)
    avg_order = (total_sales / row.total_orders) if row.total_orders else Decimal("0")
    margin = ((gross_profit / total_sales) * 100) if total_sales > 0 else Decimal("0")

    return SalesSummary(
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        total_orders=row.total_orders,
        total_sales=total_sales,
        total_cogs=total_cogs,
        gross_profit=gross_profit,
        average_order_value=avg_order.quantize(Decimal("0.01")),
        gross_margin_pct=margin.quantize(Decimal("0.01")),
    )


@router.get("/sales-by-tier", response_model=List[SalesByTierRow])
def sales_by_tier(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> List[SalesByTierRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    stmt = (
        select(
            SaleItem.tier_name_snapshot.label("tier_name"),
            func.sum(SaleItem.quantity_sold).label("total_quantity"),
            func.sum(SaleItem.line_total).label("total_revenue"),
            func.sum(SaleItem.line_cogs).label("total_cogs"),
            func.sum(SaleItem.line_profit).label("gross_profit"),
        )
        .join(Order, Order.id == SaleItem.order_id)
        .where(
            SaleItem.organization_id == current_user.organization_id,
            Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
            *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
        )
        .group_by(SaleItem.tier_name_snapshot)
        .order_by(func.sum(SaleItem.line_total).desc())
    )
    
    if target_branch_id:
        stmt = stmt.where(Order.branch_id == target_branch_id)

    rows = db.execute(stmt).all()
    return [
        SalesByTierRow(
            tier_name=r.tier_name,
            total_quantity=Decimal(r.total_quantity or 0),
            total_revenue=Decimal(r.total_revenue or 0),
            total_cogs=Decimal(r.total_cogs or 0),
            gross_profit=Decimal(r.gross_profit or 0),
        )
        for r in rows
    ]


@router.get("/profit-per-product", response_model=List[ProfitPerProductRow])
def profit_per_product(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> List[ProfitPerProductRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    stmt = (
        select(
            SaleItem.product_id,
            Product.name.label("product_name"),
            func.sum(SaleItem.base_unit_quantity).label("units_sold"),
            func.sum(SaleItem.line_total).label("total_revenue"),
            func.sum(SaleItem.line_cogs).label("total_cogs"),
            func.sum(SaleItem.line_profit).label("gross_profit"),
        )
        .join(Product, Product.id == SaleItem.product_id)
        .join(Order, Order.id == SaleItem.order_id)
        .where(
            SaleItem.organization_id == current_user.organization_id,
            Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
            *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
        )
        .group_by(SaleItem.product_id, Product.name)
        .order_by(func.sum(SaleItem.line_profit).desc())
    )

    if target_branch_id:
        stmt = stmt.where(Order.branch_id == target_branch_id)

    rows = db.execute(stmt).all()

    result = []
    for r in rows:
        revenue = Decimal(r.total_revenue or 0)
        profit = Decimal(r.gross_profit or 0)
        margin = ((profit / revenue) * 100) if revenue > 0 else Decimal("0")
        result.append(
            ProfitPerProductRow(
                product_id=r.product_id,
                product_name=r.product_name,
                units_sold=Decimal(r.units_sold or 0),
                total_revenue=revenue,
                total_cogs=Decimal(r.total_cogs or 0),
                gross_profit=profit,
                margin_pct=margin.quantize(Decimal("0.01")),
            )
        )
    return result


@router.get("/profit-per-tier", response_model=List[ProfitPerTierRow])
def profit_per_tier(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> List[ProfitPerTierRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    stmt = (
        select(
            SaleItem.tier_name_snapshot.label("tier_name"),
            func.sum(SaleItem.quantity_sold).label("units_sold"),
            func.sum(SaleItem.line_total).label("total_revenue"),
            func.sum(SaleItem.line_cogs).label("total_cogs"),
            func.sum(SaleItem.line_profit).label("gross_profit"),
        )
        .join(Order, Order.id == SaleItem.order_id)
        .where(
            SaleItem.organization_id == current_user.organization_id,
            Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
            *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
        )
        .group_by(SaleItem.tier_name_snapshot)
        .order_by(func.sum(SaleItem.line_profit).desc())
    )

    if target_branch_id:
        stmt = stmt.where(Order.branch_id == target_branch_id)

    rows = db.execute(stmt).all()

    result = []
    for r in rows:
        revenue = Decimal(r.total_revenue or 0)
        profit = Decimal(r.gross_profit or 0)
        margin = ((profit / revenue) * 100) if revenue > 0 else Decimal("0")
        result.append(
            ProfitPerTierRow(
                tier_name=r.tier_name,
                units_sold=Decimal(r.units_sold or 0),
                total_revenue=revenue,
                total_cogs=Decimal(r.total_cogs or 0),
                gross_profit=profit,
                margin_pct=margin.quantize(Decimal("0.01")),
            )
        )
    return result


# -----------------------------------------------------------------------------
# Inventory Reports
# -----------------------------------------------------------------------------
@router.get("/low-stock", response_model=List[LowStockRow])
def low_stock(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: Optional[UUID] = None,
) -> List[LowStockRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    stmt = (
        select(Product)
        .where(
            Product.organization_id == current_user.organization_id,
            Product.is_active == True,
            Product.stock_quantity_base_units <= Product.reorder_level,
        )
        .order_by(Product.stock_quantity_base_units.asc())
    )
    
    products = db.execute(stmt).scalars().all()
    return [
        LowStockRow(
            product_id=p.id,
            product_name=p.name,
            sku=p.sku,
            current_stock=p.stock_quantity_base_units,
            reorder_level=p.reorder_level,
            shortfall=(p.reorder_level - p.stock_quantity_base_units),
        )
        for p in products
    ]


@router.get("/stock-aging", response_model=List[StockAgingRow])
def stock_aging(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    min_days: int = 60,
    branch_id: Optional[UUID] = None,
) -> List[StockAgingRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    last_sale_subq = (
        select(
            InventoryMovement.product_id,
            func.max(InventoryMovement.created_at).label("last_sold_at"),
        )
        .where(
            InventoryMovement.organization_id == current_user.organization_id,
            InventoryMovement.movement_type == MovementType.SALE,
        )
        .group_by(InventoryMovement.product_id)
        .subquery()
    )

    stmt = (
        select(
            Product.id,
            Product.name,
            Product.sku,
            Product.stock_quantity_base_units,
            last_sale_subq.c.last_sold_at,
        )
        .outerjoin(last_sale_subq, last_sale_subq.c.product_id == Product.id)
        .where(
            Product.organization_id == current_user.organization_id,
            Product.is_active == True,
            Product.stock_quantity_base_units > 0,
        )
    )

    if target_branch_id:
        last_sale_subq = (
            select(
                InventoryMovement.product_id,
                func.max(InventoryMovement.created_at).label("last_sold_at"),
            )
            .where(
                InventoryMovement.organization_id == current_user.organization_id,
                InventoryMovement.movement_type == MovementType.SALE,
                InventoryMovement.branch_id == target_branch_id,
            )
            .group_by(InventoryMovement.product_id)
            .subquery()
        )
        stmt = (
            select(
                Product.id,
                Product.name,
                Product.sku,
                Product.stock_quantity_base_units,
                last_sale_subq.c.last_sold_at,
            )
            .outerjoin(last_sale_subq, last_sale_subq.c.product_id == Product.id)
            .where(
                Product.organization_id == current_user.organization_id,
                Product.is_active == True,
                Product.stock_quantity_base_units > 0,
            )
        )

    rows = db.execute(stmt).all()

    result = []
    now = datetime.utcnow()
    for r in rows:
        days = None
        if r.last_sold_at:
            last = r.last_sold_at.replace(tzinfo=None) if r.last_sold_at.tzinfo else r.last_sold_at
            days = (now - last).days
        if r.last_sold_at is None or (days is not None and days >= min_days):
            result.append(
                StockAgingRow(
                    product_id=r.id,
                    product_name=r.name,
                    sku=r.sku,
                    current_stock=r.stock_quantity_base_units,
                    last_sold_at=r.last_sold_at.isoformat() if r.last_sold_at else None,
                    days_since_last_sale=days,
                )
            )

    result.sort(
        key=lambda x: (x.days_since_last_sale is None, x.days_since_last_sale or 0),
        reverse=True,
    )
    return result


@router.get("/returns-rate", response_model=ReturnsRateRow)
def returns_rate(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> ReturnsRateRow:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    sales_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
    ]
    if target_branch_id:
        sales_filters.append(Order.branch_id == target_branch_id)

    sales = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0)).where(and_(*sales_filters))
        ).scalar() or 0
    )

    return_filters = [
        Return.organization_id == current_user.organization_id,
        *_timestamp_range(Return.created_at, from_date, to_date),
    ]
    if target_branch_id:
        return_filters.append(Return.branch_id == target_branch_id)

    returns = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Return.refund_amount), 0)).where(and_(*return_filters))
        ).scalar() or 0
    )

    rate = ((returns / sales) * 100) if sales > 0 else Decimal("0")

    return ReturnsRateRow(
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        total_sales=sales,
        total_returns=returns,
        returns_rate_pct=rate.quantize(Decimal("0.01")),
    )


@router.get("/wastage-by-reason", response_model=List[WastageByReasonRow])
def wastage_by_reason(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> List[WastageByReasonRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    stmt = (
        select(
            WastageLog.reason_category.label("reason"),
            func.sum(WastageLog.base_unit_quantity).label("total_quantity"),
            func.sum(WastageLog.financial_loss).label("total_loss"),
        )
        .where(
            WastageLog.organization_id == current_user.organization_id,
            *_timestamp_range(WastageLog.created_at, from_date, to_date),
        )
        .group_by(WastageLog.reason_category)
        .order_by(func.sum(WastageLog.financial_loss).desc())
    )

    if target_branch_id:
        stmt = stmt.where(WastageLog.branch_id == target_branch_id)

    rows = db.execute(stmt).all()

    return [
        WastageByReasonRow(
            reason=r.reason.value if hasattr(r.reason, "value") else str(r.reason),
            total_quantity=Decimal(r.total_quantity or 0),
            total_loss=Decimal(r.total_loss or 0),
        )
        for r in rows
    ]


# -----------------------------------------------------------------------------
# Financial Reports
# -----------------------------------------------------------------------------
@router.get("/profit-and-loss", response_model=ProfitAndLossResponse)
def profit_and_loss(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> ProfitAndLossResponse:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    # 1. Revenue + COGS from Orders
    order_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
    ]
    if target_branch_id:
        order_filters.append(Order.branch_id == target_branch_id)

    order_totals = db.execute(
        select(
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("revenue"),
            func.coalesce(func.sum(Order.total_cogs), 0).label("cogs"),
        ).where(and_(*order_filters))
    ).one()

    revenue = Decimal(order_totals.revenue or 0)
    cogs = Decimal(order_totals.cogs or 0)
    gross_profit = revenue - cogs
    gross_margin = ((gross_profit / revenue) * 100) if revenue > 0 else Decimal("0")

    # 2. Wastage loss
    wastage_filters = [
        WastageLog.organization_id == current_user.organization_id,
        *_timestamp_range(WastageLog.created_at, from_date, to_date),
    ]
    if target_branch_id:
        wastage_filters.append(WastageLog.branch_id == target_branch_id)

    wastage_loss = Decimal(
        db.execute(
            select(func.coalesce(func.sum(WastageLog.financial_loss), 0)).where(and_(*wastage_filters))
        ).scalar() or 0
    )

    # 3. Repair costs (parts consumed) and revenue (labor)
    repair_filters = [
        Repair.organization_id == current_user.organization_id,
        Repair.is_under_warranty == False,
        *_timestamp_range(Repair.received_at, from_date, to_date),
    ]
    if target_branch_id:
        repair_filters.append(Repair.branch_id == target_branch_id)

    repair_row = db.execute(
        select(
            func.coalesce(func.sum(Repair.parts_cost), 0).label("parts"),
            func.coalesce(func.sum(Repair.labor_cost), 0).label("labor"),
        ).where(and_(*repair_filters))
    ).one()

    repair_parts = Decimal(repair_row.parts or 0)
    repair_labor = Decimal(repair_row.labor or 0)

    # 4. Operating expenses
    expense_filters = [
        Expense.organization_id == current_user.organization_id,
        Expense.expense_date >= from_date,
        Expense.expense_date <= to_date,
    ]
    if target_branch_id:
        expense_filters.append(Expense.branch_id == target_branch_id)

    operating_expenses = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(and_(*expense_filters))
        ).scalar() or 0
    )

    # 5. Net expenses = wastage + repair parts + operating expenses
    net_expenses = wastage_loss + repair_parts + operating_expenses

    # 6. Net profit = gross profit + repair labor revenue - expenses
    net_profit = gross_profit + repair_labor - net_expenses
    net_margin = ((net_profit / revenue) * 100) if revenue > 0 else Decimal("0")

    return ProfitAndLossResponse(
        from_date=from_date.isoformat(),
        to_date=to_date.isoformat(),
        revenue=revenue,
        cogs=cogs,
        gross_profit=gross_profit,
        gross_margin_pct=gross_margin.quantize(Decimal("0.01")),
        wastage_loss=wastage_loss,
        repair_parts_cost=repair_parts,
        repair_labor_revenue=repair_labor,
        operating_expenses=operating_expenses,
        net_expenses=net_expenses,
        net_profit=net_profit,
        net_margin_pct=net_margin.quantize(Decimal("0.01")),
    )


@router.get("/repair-pnl", response_model=List[RepairPnLRow])
def repair_pnl(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> List[RepairPnLRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    filters = [
        Repair.organization_id == current_user.organization_id,
        *_timestamp_range(Repair.received_at, from_date, to_date),
    ]
    if target_branch_id:
        filters.append(Repair.branch_id == target_branch_id)

    stmt = (
        select(Repair, Product.name.label("product_name"))
        .join(Product, Product.id == Repair.product_id)
        .where(and_(*filters))
        .order_by(Repair.received_at.desc())
    )
    rows = db.execute(stmt).all()

    result = []
    for repair, product_name in rows:
        if repair.is_under_warranty:
            profit = -(repair.parts_cost or Decimal("0"))
        else:
            profit = (repair.amount_paid or Decimal("0")) - (repair.total_cost or Decimal("0"))

        result.append(
            RepairPnLRow(
                repair_number=repair.repair_number,
                product_name=product_name,
                status=repair.status.value if hasattr(repair.status, "value") else str(repair.status),
                is_under_warranty=repair.is_under_warranty,
                labor_cost=repair.labor_cost or Decimal("0"),
                parts_cost=repair.parts_cost or Decimal("0"),
                total_cost=repair.total_cost or Decimal("0"),
                amount_paid=repair.amount_paid or Decimal("0"),
                profit=profit,
            )
        )
    return result


@router.get("/supplier-payables", response_model=List[SupplierPayableRow])
def supplier_payables(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    branch_id: Optional[UUID] = None,
) -> List[SupplierPayableRow]:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    filters = [Supplier.organization_id == current_user.organization_id]
    purchase_filters = [
        Purchase.supplier_id == Supplier.id,
        Purchase.status == "RECEIVED",
    ]
    
    if target_branch_id:
        # Assuming purchases belong to a branch
        purchase_filters.append(Purchase.branch_id == target_branch_id)

    stmt = (
        select(
            Supplier.id,
            Supplier.name,
            func.coalesce(func.sum(Purchase.total_amount), 0).label("total_purchases"),
            func.coalesce(func.sum(Purchase.amount_paid), 0).label("total_paid"),
        )
        .outerjoin(Purchase, and_(*purchase_filters))
        .where(and_(*filters))
        .group_by(Supplier.id, Supplier.name)
        .order_by(Supplier.name)
    )
    rows = db.execute(stmt).all()

    result = []
    for r in rows:
        total = Decimal(r.total_purchases or 0)
        paid = Decimal(r.total_paid or 0)
        result.append(
            SupplierPayableRow(
                supplier_id=r.id,
                supplier_name=r.name,
                total_purchases=total,
                total_paid=paid,
                balance_due=total - paid,
            )
        )
    return result


# -----------------------------------------------------------------------------
# Stage B: Daily Financial Intelligence
# -----------------------------------------------------------------------------
@router.get("/daily-summary", response_model=DailyFinancialSummary)
def daily_financial_summary(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    target_date: date = Query(...),
    branch_id: Optional[UUID] = None,
) -> DailyFinancialSummary:
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    start_of_day = datetime.combine(target_date, time.min, tzinfo=timezone.utc)
    end_of_day = datetime.combine(target_date, time.max, tzinfo=timezone.utc)

    # 1. Sales & Profit (from Orders)
    order_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        Order.payment_confirmed_at >= start_of_day,
        Order.payment_confirmed_at <= end_of_day,
    ]
    if target_branch_id:
        order_filters.append(Order.branch_id == target_branch_id)

    sales_row = db.execute(
        select(
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("revenue"),
            func.coalesce(func.sum(Order.gross_profit), 0).label("profit"),
            func.coalesce(func.sum(Order.discount_total), 0).label("discounts"),
        ).where(and_(*order_filters))
    ).one()

    total_revenue = Decimal(sales_row.revenue or 0)
    gross_profit = Decimal(sales_row.profit or 0)
    total_discounts = Decimal(sales_row.discounts or 0)

    # 2. Payment Breakdown (Cash, M-Pesa, Credit)
    payment_filters = [
        Payment.organization_id == current_user.organization_id,
        Payment.status == PaymentStatus.CONFIRMED,
        Payment.confirmed_at >= start_of_day,
        Payment.confirmed_at <= end_of_day,
    ]
    if target_branch_id:
        payment_filters.append(Payment.branch_id == target_branch_id)

    payments_stmt = (
        select(
            Payment.method,
            func.coalesce(func.sum(Payment.amount), 0).label("amount"),
            func.count(Payment.id).label("count")
        )
        .where(and_(*payment_filters))
        .group_by(Payment.method)
    )
    payment_rows = db.execute(payments_stmt).all()
    
    payment_methods = []
    cash_collected = Decimal("0")
    mpesa_collected = Decimal("0")
    card_collected = Decimal("0")
    bank_collected = Decimal("0")
    credit_issued = Decimal("0")

    for row in payment_rows:
        amt = Decimal(row.amount or 0)
        method_str = row.method.value if hasattr(row.method, "value") else str(row.method)
        
        payment_methods.append(PaymentMethodSummary(method=method_str, amount=amt, count=row.count))

        if row.method == PaymentMethod.CASH:
            cash_collected += amt
        elif row.method == PaymentMethod.MPESA:
            mpesa_collected += amt
        elif row.method == PaymentMethod.CARD:
            card_collected += amt
        elif row.method == PaymentMethod.BANK_TRANSFER:
            bank_collected += amt
        elif row.method == PaymentMethod.ON_ACCOUNT:
            credit_issued += amt

    # 3. Returns (Refunds)
    return_filters = [
        Return.organization_id == current_user.organization_id,
        Return.created_at >= start_of_day,
        Return.created_at <= end_of_day,
    ]
    if target_branch_id:
        return_filters.append(Return.branch_id == target_branch_id)

    total_returns = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Return.refund_amount), 0)).where(and_(*return_filters))
        ).scalar() or 0
    )

    # 4. Expenses
    expense_filters = [
        Expense.organization_id == current_user.organization_id,
        Expense.expense_date == target_date,
    ]
    if target_branch_id:
        expense_filters.append(Expense.branch_id == target_branch_id)

    total_expenses = Decimal(
        db.execute(
            select(func.coalesce(func.sum(Expense.amount), 0)).where(and_(*expense_filters))
        ).scalar() or 0
    )

    # 5. Reconciliation (Expected cash in drawer = Cash received - Cash refunds)
    expected_cash = cash_collected - total_returns

    return DailyFinancialSummary(
        date=target_date,
        total_revenue=total_revenue,
        gross_profit=gross_profit,
        cash_collected=cash_collected,
        mpesa_collected=mpesa_collected,
        card_collected=card_collected,
        bank_collected=bank_collected,
        credit_issued=credit_issued,
        total_discounts=total_discounts,
        total_returns=total_returns,
        total_expenses=total_expenses,
        expected_cash_in_drawer=expected_cash,
        payment_methods=payment_methods,
    )


# -----------------------------------------------------------------------------
# Phase 4C: Cashier Performance
# -----------------------------------------------------------------------------
@router.get("/cashier-performance")
def cashier_performance(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: Optional[UUID] = None,
):
    """
    Returns a ranked list of cashiers by revenue for a given session (or today).
    Used by the Dashboard's "Top Cashier" card.
    """
    _check_reports_access(current_user)

    filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
    ]

    # If a session_id is provided, look up the session's date range
    if session_id:
        session = db.execute(
            select(DailySession).where(
                DailySession.id == session_id,
                DailySession.organization_id == current_user.organization_id
            )
        ).scalar_one_or_none()
        
        if session:
            # Use payment_confirmed_at to match the session's business day
            start_of_day = datetime.combine(session.session_date, time.min, tzinfo=timezone.utc)
            end_of_day = datetime.combine(session.session_date, time.max, tzinfo=timezone.utc)
            filters.append(Order.payment_confirmed_at >= start_of_day)
            filters.append(Order.payment_confirmed_at <= end_of_day)
    else:
        # Default to today if no session_id
        today = datetime.now(timezone.utc).date()
        start_of_day = datetime.combine(today, time.min, tzinfo=timezone.utc)
        end_of_day = datetime.combine(today, time.max, tzinfo=timezone.utc)
        filters.append(Order.payment_confirmed_at >= start_of_day)
        filters.append(Order.payment_confirmed_at <= end_of_day)

    # Group by cashier_id and join User to get the name
    stmt = (
        select(
            Order.cashier_id,
            User.full_name,
            func.count(Order.id).label("orders_count"),
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("revenue")
        )
        .join(User, User.id == Order.cashier_id)
        .where(and_(*filters))
        .group_by(Order.cashier_id, User.full_name)
        .order_by(func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).desc())
    )

    rows = db.execute(stmt).all()

    return [
        {
            "user_id": str(r[0]),
            "full_name": r[1] or "Unknown Cashier",
            "orders_count": r[2],
            "revenue": float(r[3] or 0)
        }
        for r in rows
    ]


# -----------------------------------------------------------------------------
# Phase 2: Financial Dashboard Trend
# -----------------------------------------------------------------------------
@router.get("/financial-trend")
def financial_trend(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
):
    """
    Returns daily/weekly/monthly sales and profit trend.
    Auto-selects granularity based on range length:
      - <= 31 days: grouped by day
      - <= 120 days: grouped by week
      - > 120 days: grouped by month
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    span_days = (to_date - from_date).days
    if span_days <= 31:
        group_format = "YYYY-MM-DD"  # Day
    elif span_days <= 120:
        group_format = "IYYY-IW"     # Week
    else:
        group_format = "YYYY-MM"     # Month

    filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        *_timestamp_range(Order.payment_confirmed_at, from_date, to_date),
    ]
    if target_branch_id:
        filters.append(Order.branch_id == target_branch_id)

    # Postgres specific date_trunc logic
    date_trunc = func.date_trunc(
        'week' if group_format == 'IYYY-IW' else ('month' if group_format == 'YYYY-MM' else 'day'),
        Order.payment_confirmed_at
    )

    stmt = (
        select(
            date_trunc.label("period"),
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("revenue"),
            func.coalesce(func.sum(Order.gross_profit), 0).label("profit"),
            func.count(Order.id).label("orders")
        )
        .where(and_(*filters))
        .group_by(date_trunc)
        .order_by(date_trunc)
    )

    rows = db.execute(stmt).all()

    return [
        {
            "date": r.period.isoformat() if hasattr(r.period, "isoformat") else str(r.period),
            "revenue": float(r.revenue or 0),
            "profit": float(r.profit or 0),
            "orders": r.orders,
        }
        for r in rows
    ]

# -----------------------------------------------------------------------------
# Phase 3: Sales Intelligence Breakdown
# -----------------------------------------------------------------------------
@router.get("/sales-breakdown")
def sales_breakdown(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    from_date: date = Query(...),
    to_date: date = Query(...),
    branch_id: Optional[UUID] = None,
):
    """
    Returns grouped sales data for categories, payment methods, and cashiers.
    All within the same date range and branch scope.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    start_utc, end_utc = _timestamp_range(Order.payment_confirmed_at, from_date, to_date)
    
    base_order_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        Order.payment_confirmed_at >= start_utc,
        Order.payment_confirmed_at < end_utc,
    ]
    if target_branch_id:
        base_order_filters.append(Order.branch_id == target_branch_id)

    # 1. Sales by Category
    cat_stmt = (
        select(
            ProductCategory.name.label("category_name"),
            func.coalesce(func.sum(SaleItem.line_total), 0).label("revenue")
        )
        .select_from(SaleItem)
        .join(Order, Order.id == SaleItem.order_id)
        .join(Product, Product.id == SaleItem.product_id)
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(and_(*base_order_filters))
        .group_by(ProductCategory.name)
    )
    cat_rows = db.execute(cat_stmt).all()
    categories = [
        {"category": r.category_name or "Uncategorized", "revenue": float(r.revenue or 0)}
        for r in cat_rows
    ]

    # 2. Sales by Payment Method
    pay_stmt = (
        select(
            Payment.method.label("method"),
            func.coalesce(func.sum(Payment.amount), 0).label("amount"),
            func.count(Payment.id).label("count")
        )
        .select_from(Payment)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .join(Order, Order.id == PaymentAllocation.order_id)
        .where(and_(*base_order_filters), Payment.status == PaymentStatus.CONFIRMED)
        .group_by(Payment.method)
    )
    pay_rows = db.execute(pay_stmt).all()
    payment_methods = [
        {
            "method": r.method.value if hasattr(r.method, "value") else str(r.method),
            "amount": float(r.amount or 0),
            "count": r.count
        }
        for r in pay_rows
    ]

    # 3. Sales by Cashier (Only if they have permission to view reports)
    cashier_stmt = (
        select(
            User.full_name.label("cashier_name"),
            func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).label("revenue"),
            func.count(Order.id).label("orders_count")
        )
        .join(User, User.id == Order.cashier_id)
        .where(and_(*base_order_filters))
        .group_by(User.full_name)
        .order_by(func.coalesce(func.sum(Order.subtotal - Order.discount_total), 0).desc())
    )
    cashier_rows = db.execute(cashier_stmt).all()
    cashiers = [
        {
            "cashier": r.cashier_name or "Unknown",
            "revenue": float(r.revenue or 0),
            "orders": r.orders_count
        }
        for r in cashier_rows
    ]

    return {
        "categories": categories,
        "payment_methods": payment_methods,
        "cashiers": cashiers
    }