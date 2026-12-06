from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.cash_adjustment import CashAdjustment
from app.models.enums import (
    MovementType,
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    PurchaseStatus,
    RestockAction,
    ReturnStatus,
    Role,
)
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, SaleItem
from app.models.product import Product
from app.models.product_category import ProductCategory
from app.models.returns import Return, ReturnItem
from app.models.user import User
from app.models.wastage import WastageLog
from app.models.repair import Repair
from app.models.supplier import Supplier
from app.models.purchase import Purchase
from app.models.expense import Expense
from app.models.payment import Payment
from app.models.daily_session import DailySession
from app.models.session_payment_channel import SessionPaymentChannel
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


# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
def _timestamp_range(column, from_date: date, to_date: date):
    """
    UTC timestamp range.

    Kept for the multi-branch owner case where a single coherent local-day
    bucket cannot be produced. All other endpoints use
    _branch_timestamp_condition.
    """
    start = datetime.combine(from_date, time.min, tzinfo=timezone.utc)
    end = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return column >= start, column < end


def _comparison_range(from_date: date, to_date: date) -> tuple[date, date]:
    span_days = (to_date - from_date).days + 1
    prev_to = from_date - timedelta(days=1)
    prev_from = prev_to - timedelta(days=span_days - 1)
    return prev_from, prev_to


def _check_reports_access(user: User):
    if user.role not in [Role.OWNER, Role.MANAGER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")


def _resolve_branch_scope(
    user: User,
    requested_branch_id: Optional[UUID],
) -> Optional[UUID]:
    """Owners may request an organization-wide report; other roles are branch-bound."""
    if user.role == Role.OWNER:
        return requested_branch_id

    if user.branch_id is None:
        raise HTTPException(
            status_code=403,
            detail="Your account must be assigned to a branch to view reports.",
        )

    if requested_branch_id is not None and requested_branch_id != user.branch_id:
        raise HTTPException(
            status_code=403,
            detail="You do not have access to the requested branch.",
        )

    return user.branch_id


def _branch_timestamp_condition(
    db: Session,
    organization_id: UUID,
    target_branch_id: Optional[UUID],
    branch_column,
    timestamp_column,
    from_date: date,
    to_date: date,
):
    """
    Return a branch-aware timestamp condition, one window per branch's
    configured timezone. A date range is inclusive at the business-date level.
    """
    if from_date > to_date:
        raise HTTPException(
            status_code=422,
            detail="from_date cannot be later than to_date.",
        )
    branch_query = select(
        Branch.id,
        Branch.name,
        Branch.timezone,
    ).where(
        Branch.organization_id == organization_id,
    )

    if target_branch_id is not None:
        branch_query = branch_query.where(Branch.id == target_branch_id)

    branches = db.execute(branch_query).all()

    if not branches:
        return false()

    conditions = []

    for branch in branches:
        try:
            branch_timezone = ZoneInfo(branch.timezone or "Africa/Nairobi")
        except ZoneInfoNotFoundError:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Branch '{branch.name}' has an invalid timezone "
                    f"('{branch.timezone}'). Correct the branch timezone "
                    "before generating this report."
                ),
            )

        start_utc = datetime.combine(
            from_date,
            time.min,
            tzinfo=branch_timezone,
        ).astimezone(timezone.utc)

        end_utc = datetime.combine(
            to_date + timedelta(days=1),
            time.min,
            tzinfo=branch_timezone,
        ).astimezone(timezone.utc)

        conditions.append(
            and_(
                branch_column == branch.id,
                timestamp_column >= start_utc,
                timestamp_column < end_utc,
            )
        )

    return or_(*conditions)


def _single_branch_timezone(
    db: Session,
    organization_id: UUID,
    target_branch_id: Optional[UUID],
) -> Optional[str]:
    if target_branch_id is None:
        return None

    row = db.execute(
        select(Branch.timezone).where(
            Branch.organization_id == organization_id,
            Branch.id == target_branch_id,
        )
    ).first()

    if not row:
        return None

    return row[0] or "Africa/Nairobi"


def _live_stock_subq(organization_id: UUID):
    """
    Per (branch_id, product_id) live stock derived from InventoryMovement.

    InventoryMovement is the append-only ledger and is the authoritative
    source of stock quantity. Product.stock_quantity_base_units is a cache
    derived from the ledger and is known to drift; reports must not rely on
    it for live stock questions.
    """
    return (
        select(
            InventoryMovement.branch_id.label("branch_id"),
            InventoryMovement.product_id.label("product_id"),
            func.coalesce(
                func.sum(InventoryMovement.base_qty_change), 0
            ).label("live_qty"),
        )
        .where(InventoryMovement.organization_id == organization_id)
        .group_by(InventoryMovement.branch_id, InventoryMovement.product_id)
        .subquery()
    )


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

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        date_filter,
    ]

    row = db.execute(
        select(
            func.count(Order.id).label("total_orders"),
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total), 0
            ).label("total_sales"),
            func.coalesce(func.sum(Order.total_cogs), 0).label("total_cogs"),
            func.coalesce(func.sum(Order.gross_profit), 0).label("gross_profit"),
        ).where(and_(*filters))
    ).one()

    total_sales = Decimal(row.total_sales or 0)
    total_cogs = Decimal(row.total_cogs or 0)
    gross_profit = Decimal(row.gross_profit or 0)
    avg_order = (
        total_sales / row.total_orders
        if row.total_orders
        else Decimal("0")
    )
    margin = (
        (gross_profit / total_sales) * 100
        if total_sales > 0
        else Decimal("0")
    )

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

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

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
            date_filter,
        )
        .group_by(SaleItem.tier_name_snapshot)
        .order_by(func.sum(SaleItem.line_total).desc())
    )

    rows = db.execute(stmt).all()

    return [
        SalesByTierRow(
            tier_name=row.tier_name,
            total_quantity=Decimal(row.total_quantity or 0),
            total_revenue=Decimal(row.total_revenue or 0),
            total_cogs=Decimal(row.total_cogs or 0),
            gross_profit=Decimal(row.gross_profit or 0),
        )
        for row in rows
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

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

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
            date_filter,
        )
        .group_by(SaleItem.product_id, Product.name)
        .order_by(func.sum(SaleItem.line_profit).desc())
    )

    rows = db.execute(stmt).all()

    result = []

    for row in rows:
        revenue = Decimal(row.total_revenue or 0)
        profit = Decimal(row.gross_profit or 0)
        margin = (
            (profit / revenue) * 100
            if revenue > 0
            else Decimal("0")
        )

        result.append(
            ProfitPerProductRow(
                product_id=row.product_id,
                product_name=row.product_name,
                units_sold=Decimal(row.units_sold or 0),
                total_revenue=revenue,
                total_cogs=Decimal(row.total_cogs or 0),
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

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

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
            date_filter,
        )
        .group_by(SaleItem.tier_name_snapshot)
        .order_by(func.sum(SaleItem.line_profit).desc())
    )

    rows = db.execute(stmt).all()
    result = []

    for row in rows:
        revenue = Decimal(row.total_revenue or 0)
        profit = Decimal(row.gross_profit or 0)
        margin = (
            (profit / revenue) * 100
            if revenue > 0
            else Decimal("0")
        )

        result.append(
            ProfitPerTierRow(
                tier_name=row.tier_name,
                units_sold=Decimal(row.units_sold or 0),
                total_revenue=revenue,
                total_cogs=Decimal(row.total_cogs or 0),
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
    """
    Live low-stock list, computed from the InventoryMovement ledger.

    Branch-scoped. Stock quantity comes from SUM(InventoryMovement.base_qty_change)
    per (branch_id, product_id), not the drifting cache.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    live_stock = _live_stock_subq(current_user.organization_id)

    filters = [
        Product.organization_id == current_user.organization_id,
        Product.is_active == True,
    ]

    if target_branch_id is not None:
        filters.append(Product.branch_id == target_branch_id)

    stmt = (
        select(
            Product.id,
            Product.name,
            Product.sku,
            Product.reorder_level,
            func.coalesce(live_stock.c.live_qty, 0).label("live_qty"),
        )
        .outerjoin(
            live_stock,
            and_(
                live_stock.c.product_id == Product.id,
                live_stock.c.branch_id == Product.branch_id,
            ),
        )
        .where(
            and_(
                *filters,
                func.coalesce(live_stock.c.live_qty, 0)
                <= Product.reorder_level,
            )
        )
        .order_by(func.coalesce(live_stock.c.live_qty, 0).asc())
    )

    rows = db.execute(stmt).all()

    return [
        LowStockRow(
            product_id=row.id,
            product_name=row.name,
            sku=row.sku,
            current_stock=Decimal(row.live_qty or 0),
            reorder_level=Decimal(row.reorder_level or 0),
            shortfall=(
                Decimal(row.reorder_level or 0)
                - Decimal(row.live_qty or 0)
            ),
        )
        for row in rows
    ]


@router.get("/stock-aging", response_model=List[StockAgingRow])
def stock_aging(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    min_days: int = Query(60, ge=0),
    branch_id: Optional[UUID] = None,
) -> List[StockAgingRow]:
    """
    Stock aging: products with live stock that has not sold in at least
    min_days. Live stock comes from InventoryMovement; products with
    live_qty <= 0 are excluded.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    live_stock = _live_stock_subq(current_user.organization_id)

    # Last-sale timestamps must be branch-specific. The same product can sell
    # at different times in different branches, even when the product record is
    # shared by the organization.
    last_sale_subq = (
        select(
            InventoryMovement.branch_id.label("branch_id"),
            InventoryMovement.product_id.label("product_id"),
            func.max(InventoryMovement.created_at).label("last_sold_at"),
        )
        .where(
            InventoryMovement.organization_id == current_user.organization_id,
            InventoryMovement.movement_type == MovementType.SALE,
        )
        .group_by(
            InventoryMovement.branch_id,
            InventoryMovement.product_id,
        )
        .subquery()
    )

    product_filters = [
        Product.organization_id == current_user.organization_id,
        Product.is_active == True,
    ]

    if target_branch_id is not None:
        product_filters.append(Product.branch_id == target_branch_id)

    stmt = (
        select(
            Product.id,
            Product.name,
            Product.sku,
            func.coalesce(live_stock.c.live_qty, 0).label("live_qty"),
            last_sale_subq.c.last_sold_at,
        )
        .outerjoin(
            live_stock,
            and_(
                live_stock.c.product_id == Product.id,
                live_stock.c.branch_id == Product.branch_id,
            ),
        )
        .outerjoin(
            last_sale_subq,
            and_(
                last_sale_subq.c.product_id == Product.id,
                last_sale_subq.c.branch_id == Product.branch_id,
            ),
        )
        .where(
            and_(
                *product_filters,
                func.coalesce(live_stock.c.live_qty, 0) > 0,
            )
        )
    )

    rows = db.execute(stmt).all()
    result = []
    now = datetime.now(timezone.utc)

    for row in rows:
        days = None

        if row.last_sold_at:
            last = row.last_sold_at
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            days = (now - last).days

        if row.last_sold_at is None or (
            days is not None and days >= min_days
        ):
            result.append(
                StockAgingRow(
                    product_id=row.id,
                    product_name=row.name,
                    sku=row.sku,
                    current_stock=Decimal(row.live_qty or 0),
                    last_sold_at=(
                        row.last_sold_at.isoformat()
                        if row.last_sold_at
                        else None
                    ),
                    days_since_last_sale=days,
                )
            )

    result.sort(
        key=lambda item: (
            item.days_since_last_sale is None,
            item.days_since_last_sale or 0,
        ),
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

    sales_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    sales_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        sales_date_filter,
    ]

    sales = Decimal(
        db.execute(
            select(
                func.coalesce(
                    func.sum(Order.subtotal - Order.discount_total),
                    0,
                )
            ).where(and_(*sales_filters))
        ).scalar()
        or 0
    )

    returns_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Return.branch_id,
        timestamp_column=Return.created_at,
        from_date=from_date,
        to_date=to_date,
    )

    return_filters = [
        Return.organization_id == current_user.organization_id,
        Return.status == ReturnStatus.COMPLETED,
        returns_date_filter,
    ]

    returns = Decimal(
        db.execute(
            select(
                func.coalesce(func.sum(Return.refund_amount), 0)
            ).where(and_(*return_filters))
        ).scalar()
        or 0
    )

    rate = (
        (returns / sales) * 100
        if sales > 0
        else Decimal("0")
    )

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

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=WastageLog.branch_id,
        timestamp_column=WastageLog.created_at,
        from_date=from_date,
        to_date=to_date,
    )

    stmt = (
        select(
            WastageLog.reason_category.label("reason"),
            func.sum(WastageLog.base_unit_quantity).label("total_quantity"),
            func.sum(WastageLog.financial_loss).label("total_loss"),
        )
        .where(
            WastageLog.organization_id == current_user.organization_id,
            date_filter,
        )
        .group_by(WastageLog.reason_category)
        .order_by(func.sum(WastageLog.financial_loss).desc())
    )

    rows = db.execute(stmt).all()

    return [
        WastageByReasonRow(
            reason=(
                row.reason.value
                if hasattr(row.reason, "value")
                else str(row.reason)
            ),
            total_quantity=Decimal(row.total_quantity or 0),
            total_loss=Decimal(row.total_loss or 0),
        )
        for row in rows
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
    legacy: bool = Query(
        False,
        description=(
            "When true, returns are ignored (old behaviour). "
            "Default false applies completed-return adjustments. "
            "Temporary flag - will be removed once the new calculation is verified."
        ),
    ),
) -> ProfitAndLossResponse:
    """
    Profit and loss for the selected period.

    Returns are subtracted from revenue, and COGS is reversed only for
    RESTOCK'd items. WRITE_OFF items become wastage (already counted in
    wastage_loss). Repair logic is unchanged in this phase.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    order_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    order_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
        order_date_filter,
    ]

    order_totals = db.execute(
        select(
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).label("revenue"),
            func.coalesce(func.sum(Order.total_cogs), 0).label("cogs"),
        ).where(and_(*order_filters))
    ).one()

    order_revenue = Decimal(order_totals.revenue or 0)
    order_cogs = Decimal(order_totals.cogs or 0)

    returns_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Return.branch_id,
        timestamp_column=Return.created_at,
        from_date=from_date,
        to_date=to_date,
    )

    return_filters = [
        Return.organization_id == current_user.organization_id,
        Return.status == ReturnStatus.COMPLETED,
        returns_date_filter,
    ]

    returns_revenue_reduction = Decimal("0")
    returns_cogs_reduction = Decimal("0")

    if not legacy:
        returns_revenue_reduction = Decimal(
            db.execute(
                select(
                    func.coalesce(func.sum(Return.refund_amount), 0)
                ).where(and_(*return_filters))
            ).scalar()
            or 0
        )

        returns_cogs_reduction = Decimal(
            db.execute(
                select(
                    func.coalesce(
                        func.sum(
                            ReturnItem.quantity_returned
                            * SaleItem.cost_per_base_unit_snapshot
                        ),
                        0,
                    )
                )
                .join(Return, Return.id == ReturnItem.return_id)
                .join(SaleItem, SaleItem.id == ReturnItem.sale_item_id)
                .where(
                    and_(
                        *return_filters,
                        ReturnItem.organization_id == current_user.organization_id,
                        ReturnItem.restock_action == RestockAction.RESTOCK,
                    )
                )
            ).scalar()
            or 0
        )

    revenue = order_revenue - returns_revenue_reduction
    cogs = order_cogs - returns_cogs_reduction
    gross_profit = revenue - cogs
    gross_margin = (
        (gross_profit / revenue) * 100
        if revenue > 0
        else Decimal("0")
    )

    wastage_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=WastageLog.branch_id,
        timestamp_column=WastageLog.created_at,
        from_date=from_date,
        to_date=to_date,
    )

    wastage_filters = [
        WastageLog.organization_id == current_user.organization_id,
        wastage_date_filter,
    ]

    wastage_loss = Decimal(
        db.execute(
            select(
                func.coalesce(func.sum(WastageLog.financial_loss), 0)
            ).where(and_(*wastage_filters))
        ).scalar()
        or 0
    )

    repair_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Repair.branch_id,
        timestamp_column=Repair.received_at,
        from_date=from_date,
        to_date=to_date,
    )

    repair_filters = [
        Repair.organization_id == current_user.organization_id,
        Repair.is_under_warranty == False,
        repair_date_filter,
    ]

    repair_row = db.execute(
        select(
            func.coalesce(func.sum(Repair.parts_cost), 0).label("parts"),
            func.coalesce(func.sum(Repair.labor_cost), 0).label("labor"),
        ).where(and_(*repair_filters))
    ).one()

    repair_parts = Decimal(repair_row.parts or 0)
    repair_labor = Decimal(repair_row.labor or 0)

    expense_filters = [
        Expense.organization_id == current_user.organization_id,
        Expense.expense_date >= from_date,
        Expense.expense_date <= to_date,
    ]

    if target_branch_id is not None:
        expense_filters.append(Expense.branch_id == target_branch_id)

    operating_expenses = Decimal(
        db.execute(
            select(
                func.coalesce(func.sum(Expense.amount), 0)
            ).where(and_(*expense_filters))
        ).scalar()
        or 0
    )

    net_expenses = (
        wastage_loss
        + repair_parts
        + operating_expenses
    )

    net_profit = gross_profit + repair_labor - net_expenses
    net_margin = (
        (net_profit / revenue) * 100
        if revenue > 0
        else Decimal("0")
    )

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
        returns_revenue_reduction=returns_revenue_reduction,
        returns_cogs_reduction=returns_cogs_reduction,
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
    """
    Known limitation: repair parts and labour are reported with the
    pre-existing semantics. Deferred for a later phase.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Repair.branch_id,
        timestamp_column=Repair.received_at,
        from_date=from_date,
        to_date=to_date,
    )

    filters = [
        Repair.organization_id == current_user.organization_id,
        date_filter,
    ]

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
            profit = (
                (repair.amount_paid or Decimal("0"))
                - (repair.total_cost or Decimal("0"))
            )

        result.append(
            RepairPnLRow(
                repair_number=repair.repair_number,
                product_name=product_name,
                status=(
                    repair.status.value
                    if hasattr(repair.status, "value")
                    else str(repair.status)
                ),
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
    """
    As-of-now supplier liabilities. Reports a balance, not a flow.

    Only RECEIVED purchases count. balance_due is clamped to zero so
    overpayments do not silently reduce other liabilities.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    purchase_filters = [
        Purchase.supplier_id == Supplier.id,
        Purchase.organization_id == current_user.organization_id,
        Purchase.status == PurchaseStatus.RECEIVED,
    ]

    if target_branch_id is not None:
        purchase_filters.append(Purchase.branch_id == target_branch_id)

    stmt = (
        select(
            Supplier.id,
            Supplier.name,
            func.coalesce(
                func.sum(Purchase.total_amount), 0
            ).label("total_purchases"),
            func.coalesce(
                func.sum(Purchase.amount_paid), 0
            ).label("total_paid"),
        )
        .outerjoin(Purchase, and_(*purchase_filters))
        .where(Supplier.organization_id == current_user.organization_id)
        .group_by(Supplier.id, Supplier.name)
        .order_by(Supplier.name)
    )

    rows = db.execute(stmt).all()
    result = []

    for row in rows:
        total = Decimal(row.total_purchases or 0)
        paid = Decimal(row.total_paid or 0)
        balance = total - paid

        if balance <= 0:
            continue

        result.append(
            SupplierPayableRow(
                supplier_id=row.id,
                supplier_name=row.name,
                total_purchases=total,
                total_paid=paid,
                balance_due=balance,
            )
        )

    return result


# -----------------------------------------------------------------------------
# Daily Financial Intelligence
# -----------------------------------------------------------------------------
@router.get("/daily-summary", response_model=DailyFinancialSummary)
def daily_financial_summary(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    target_date: Optional[date] = Query(None),
    from_date: Optional[date] = Query(None),
    to_date: Optional[date] = Query(None),
    branch_id: Optional[UUID] = None,
) -> DailyFinancialSummary:
    """
    Financial summary for one business day or a selected date range.

    Financial rules:
        - Cash collected = cash tendered minus change given.
        - M-Pesa, card and bank = confirmed payment amounts.
        - ON_ACCOUNT = credit issued, not actual cash received.
        - Only confirmed payments are counted.
        - Only completed returns are counted.
        - Only cash refunds reduce expected drawer cash.
        - expected_cash_in_drawer includes signed cash adjustments and
          cash-paid expenses (only those with payment_method = 'cash').
        - CashierTransfer nets to zero at branch level, so it is excluded.
        - For a single business day, expected drawer cash includes the
          opening cash float from that day's session(s). For a date range,
          expected_cash_in_drawer remains net cash movement over the period;
          drawer balances are not summed across different days.
    """
    _check_reports_access(current_user)

    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    if target_date is not None:
        if from_date is not None or to_date is not None:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Use either target_date or from_date/to_date, "
                    "not both."
                ),
            )
        from_date = target_date
        to_date = target_date

    if from_date is None or to_date is None:
        raise HTTPException(
            status_code=422,
            detail="Provide target_date or both from_date and to_date.",
        )

    if from_date > to_date:
        raise HTTPException(
            status_code=422,
            detail="from_date cannot be later than to_date.",
        )

    if current_user.role != Role.OWNER and target_branch_id is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Your account must be assigned to a branch "
                "to view this report."
            ),
        )

    organization_id = current_user.organization_id

    order_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    order_filters = [
        Order.organization_id == organization_id,
        Order.status.in_([
            OrderStatus.PAID,
            OrderStatus.PARTIALLY_PAID,
        ]),
        order_date_filter,
    ]

    sales_row = db.execute(
        select(
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).label("revenue"),
            func.coalesce(
                func.sum(Order.gross_profit),
                0,
            ).label("profit"),
            func.coalesce(
                func.sum(Order.discount_total),
                0,
            ).label("discounts"),
        ).where(and_(*order_filters))
    ).one()

    total_revenue = Decimal(sales_row.revenue or 0)
    gross_profit = Decimal(sales_row.profit or 0)
    total_discounts = Decimal(sales_row.discounts or 0)

    payment_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=organization_id,
        target_branch_id=target_branch_id,
        branch_column=Payment.branch_id,
        timestamp_column=Payment.confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    payment_filters = [
        Payment.organization_id == organization_id,
        Payment.status == PaymentStatus.CONFIRMED,
        Payment.confirmed_at.is_not(None),
        payment_date_filter,
    ]

    payment_rows = db.execute(
        select(
            Payment.method,
            func.coalesce(
                func.sum(Payment.amount),
                0,
            ).label("amount"),
            func.coalesce(
                func.sum(Payment.change_given),
                0,
            ).label("change_given"),
            func.count(Payment.id).label("count"),
        )
        .where(and_(*payment_filters))
        .group_by(Payment.method)
    ).all()

    payment_methods = []

    cash_collected = Decimal("0.00")
    mpesa_collected = Decimal("0.00")
    card_collected = Decimal("0.00")
    bank_collected = Decimal("0.00")
    credit_issued = Decimal("0.00")

    for row in payment_rows:
        gross_amount = Decimal(row.amount or 0)
        change_given = Decimal(row.change_given or 0)

        method_value = (
            row.method.value
            if hasattr(row.method, "value")
            else str(row.method)
        )

        if row.method == PaymentMethod.CASH:
            amount = gross_amount - change_given
            cash_collected += amount
        else:
            amount = gross_amount

            if row.method == PaymentMethod.MPESA:
                mpesa_collected += amount
            elif row.method == PaymentMethod.CARD:
                card_collected += amount
            elif row.method == PaymentMethod.BANK_TRANSFER:
                bank_collected += amount
            elif row.method == PaymentMethod.ON_ACCOUNT:
                credit_issued += amount

        payment_methods.append(
            PaymentMethodSummary(
                method=method_value,
                amount=amount,
                count=row.count,
            )
        )

    return_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=organization_id,
        target_branch_id=target_branch_id,
        branch_column=Return.branch_id,
        timestamp_column=Return.created_at,
        from_date=from_date,
        to_date=to_date,
    )

    return_filters = [
        Return.organization_id == organization_id,
        Return.status == ReturnStatus.COMPLETED,
        return_date_filter,
    ]

    total_returns = Decimal(
        db.execute(
            select(
                func.coalesce(
                    func.sum(Return.refund_amount),
                    0,
                )
            ).where(and_(*return_filters))
        ).scalar()
        or 0
    )

    cash_refund_filters = [
        *return_filters,
        Return.refund_method == PaymentMethod.CASH,
    ]

    cash_refunds = Decimal(
        db.execute(
            select(
                func.coalesce(
                    func.sum(Return.refund_amount),
                    0,
                )
            ).where(and_(*cash_refund_filters))
        ).scalar()
        or 0
    )

    expense_filters = [
        Expense.organization_id == organization_id,
        Expense.expense_date >= from_date,
        Expense.expense_date <= to_date,
    ]

    if target_branch_id is not None:
        expense_filters.append(
            Expense.branch_id == target_branch_id
        )

    total_expenses = Decimal(
        db.execute(
            select(
                func.coalesce(
                    func.sum(Expense.amount),
                    0,
                )
            ).where(and_(*expense_filters))
        ).scalar()
        or 0
    )

    # Cash-paid expenses only, for drawer reconciliation.
    cash_expense_filters = [
        *expense_filters,
        func.lower(func.trim(Expense.payment_method)) == "cash",
    ]

    cash_expenses = Decimal(
        db.execute(
            select(
                func.coalesce(
                    func.sum(Expense.amount),
                    0,
                )
            ).where(and_(*cash_expense_filters))
        ).scalar()
        or 0
    )

    # Signed cash adjustments (petty cash, deposits, owner draws, injections).
    adjustment_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=organization_id,
        target_branch_id=target_branch_id,
        branch_column=CashAdjustment.branch_id,
        timestamp_column=CashAdjustment.recorded_at,
        from_date=from_date,
        to_date=to_date,
    )

    cash_adjustments_net = Decimal(
        db.execute(
            select(
                func.coalesce(func.sum(CashAdjustment.amount), 0)
            ).where(
                and_(
                    CashAdjustment.organization_id == organization_id,
                    adjustment_date_filter,
                )
            )
        ).scalar()
        or 0
    )

    # Opening float is meaningful for one business day. For an aggregate
    # date range, sum only the movements: adding opening balances from several
    # days would double-count cash carried forward between sessions.
    opening_cash = Decimal("0.00")
    if from_date == to_date:
        opening_session_rows = db.execute(
            select(
                DailySession.id,
                DailySession.opening_cash,
                func.coalesce(
                    func.sum(SessionPaymentChannel.opening_balance), 0
                ).label("channel_opening_cash"),
                func.count(SessionPaymentChannel.id).label("cash_channel_count"),
            )
            .outerjoin(
                SessionPaymentChannel,
                and_(
                    SessionPaymentChannel.session_id == DailySession.id,
                    SessionPaymentChannel.method == PaymentMethod.CASH.value,
                ),
            )
            .where(
                DailySession.organization_id == organization_id,
                DailySession.session_date == from_date,
                *(
                    [DailySession.branch_id == target_branch_id]
                    if target_branch_id is not None
                    else []
                ),
            )
            .group_by(DailySession.id, DailySession.opening_cash)
        ).all()

        for session_row in opening_session_rows:
            if session_row.cash_channel_count:
                opening_cash += Decimal(session_row.channel_opening_cash or 0)
            else:
                # Compatibility for older sessions created before channel
                # rows were populated: opening_cash mirrors the cash channel.
                opening_cash += Decimal(session_row.opening_cash or 0)

    # CashierTransfer is zero-sum at branch level and is excluded.
    # Single-day result = opening float + net cash movement.
    # Multi-day result = net cash movement across the selected period.
    expected_cash = (
        opening_cash
        + cash_collected
        - cash_refunds
        + cash_adjustments_net
        - cash_expenses
    )

    return DailyFinancialSummary(
        date=(
            from_date
            if from_date == to_date
            else None
        ),
        from_date=from_date,
        to_date=to_date,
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
# Cashier Performance
# -----------------------------------------------------------------------------
@router.get("/cashier-performance")
def cashier_performance(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    session_id: Optional[UUID] = None,
):
    _check_reports_access(current_user)

    organization_id = current_user.organization_id
    branch_scope = _resolve_branch_scope(current_user, None)

    if branch_scope is not None:
        effective_branches = [branch_scope]
    else:
        effective_branches = None

    filters = [
        Order.organization_id == organization_id,
        Order.status.in_([
            OrderStatus.PAID,
            OrderStatus.PARTIALLY_PAID,
        ]),
    ]

    if session_id is not None:
        session_q = select(DailySession).where(
            DailySession.id == session_id,
            DailySession.organization_id == organization_id,
        )
        if effective_branches is not None:
            session_q = session_q.where(
                DailySession.branch_id.in_(effective_branches)
            )
        session = db.execute(session_q).scalar_one_or_none()

        if session is None:
            raise HTTPException(
                status_code=404,
                detail="Session not found or not accessible.",
            )

        session_branch_id = session.branch_id
        # A session belongs to exactly one branch, including when an owner is
        # viewing organization-wide reports.
        filters.append(Order.branch_id == session_branch_id)
        tz_name = _single_branch_timezone(
            db, organization_id, session_branch_id
        ) or "Africa/Nairobi"
        try:
            branch_tz = ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            branch_tz = ZoneInfo("Africa/Nairobi")

        start_local = datetime.combine(
            session.session_date, time.min, tzinfo=branch_tz
        )
        end_local = start_local + timedelta(days=1)
        start_utc = start_local.astimezone(timezone.utc)
        end_utc = end_local.astimezone(timezone.utc)

        filters.append(Order.payment_confirmed_at >= start_utc)
        filters.append(Order.payment_confirmed_at < end_utc)

        if effective_branches is not None:
            filters.append(Order.branch_id.in_(effective_branches))

    else:
        # Each branch's "today" is determined in that branch's own timezone.
        # This matters for owners viewing multiple branches across timezones.
        branch_query = select(
            Branch.id,
            Branch.name,
            Branch.timezone,
        ).where(Branch.organization_id == organization_id)
        if effective_branches is not None:
            branch_query = branch_query.where(Branch.id.in_(effective_branches))

        branch_rows = db.execute(branch_query).all()
        local_day_conditions = []
        for branch in branch_rows:
            try:
                branch_tz = ZoneInfo(branch.timezone or "Africa/Nairobi")
            except ZoneInfoNotFoundError:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Branch '{branch.name}' has an invalid timezone "
                        f"('{branch.timezone}'). Correct the branch timezone "
                        "before generating this report."
                    ),
                )

            today_local = datetime.now(branch_tz).date()
            start_local = datetime.combine(today_local, time.min, tzinfo=branch_tz)
            end_local = datetime.combine(
                today_local + timedelta(days=1), time.min, tzinfo=branch_tz
            )
            local_day_conditions.append(
                and_(
                    Order.branch_id == branch.id,
                    Order.payment_confirmed_at >= start_local.astimezone(timezone.utc),
                    Order.payment_confirmed_at < end_local.astimezone(timezone.utc),
                )
            )

        filters.append(or_(*local_day_conditions) if local_day_conditions else false())

    stmt = (
        select(
            Order.cashier_id,
            User.full_name,
            func.count(Order.id).label("orders_count"),
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).label("revenue"),
        )
        .join(User, User.id == Order.cashier_id)
        .where(
            and_(
                *filters,
                User.organization_id == organization_id,
            )
        )
        .group_by(Order.cashier_id, User.full_name)
        .order_by(
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).desc()
        )
    )

    rows = db.execute(stmt).all()

    return [
        {
            "user_id": str(row[0]),
            "full_name": row[1] or "Unknown Cashier",
            "orders_count": row[2],
            "revenue": float(row[3] or 0),
        }
        for row in rows
    ]


# -----------------------------------------------------------------------------
# Financial Dashboard Trend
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
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(current_user, branch_id)

    if from_date > to_date:
        raise HTTPException(
            status_code=422,
            detail="from_date cannot be later than to_date.",
        )

    span_days = (to_date - from_date).days
    if span_days <= 31:
        group_unit = "day"
    elif span_days <= 120:
        group_unit = "week"
    else:
        group_unit = "month"

    # Compute each order's bucket in its own branch timezone. This supports
    # owners aggregating branches with different timezone settings without
    # reverting the whole organization to UTC boundaries.
    date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )
    local_timezone = func.coalesce(
        func.nullif(func.trim(Branch.timezone), ""),
        "Africa/Nairobi",
    )
    bucket_expr = func.date_trunc(
        group_unit,
        func.timezone(local_timezone, Order.payment_confirmed_at),
    )

    stmt = (
        select(
            bucket_expr.label("period"),
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).label("revenue"),
            func.coalesce(func.sum(Order.gross_profit), 0).label("profit"),
            func.count(Order.id).label("orders"),
        )
        .join(
            Branch,
            and_(
                Branch.id == Order.branch_id,
                Branch.organization_id == current_user.organization_id,
            ),
        )
        .where(
            Order.organization_id == current_user.organization_id,
            Order.status.in_([OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]),
            date_filter,
        )
        .group_by(bucket_expr)
        .order_by(bucket_expr)
    )

    rows = db.execute(stmt).all()
    return [
        {
            "date": (
                row.period.isoformat()
                if hasattr(row.period, "isoformat")
                else str(row.period)
            ),
            "revenue": float(row.revenue or 0),
            "profit": float(row.profit or 0),
            "orders": row.orders,
        }
        for row in rows
    ]


# -----------------------------------------------------------------------------
# Sales Intelligence Breakdown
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
    Grouped sales data for categories, payment methods and cashiers.

    Payment methods aggregated directly from Payment (confirmed only),
    matching /daily-summary. PaymentAllocation is not joined because a
    single payment may allocate to multiple orders, which would duplicate
    the payment amount.
    """
    _check_reports_access(current_user)
    target_branch_id = _resolve_branch_scope(
        current_user,
        branch_id,
    )

    if from_date > to_date:
        raise HTTPException(
            status_code=422,
            detail="from_date cannot be later than to_date.",
        )

    order_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Order.branch_id,
        timestamp_column=Order.payment_confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    base_order_filters = [
        Order.organization_id == current_user.organization_id,
        Order.status.in_([
            OrderStatus.PAID,
            OrderStatus.PARTIALLY_PAID,
        ]),
        order_date_filter,
    ]

    cat_stmt = (
        select(
            ProductCategory.name.label("category_name"),
            func.coalesce(
                func.sum(SaleItem.line_total),
                0,
            ).label("revenue"),
        )
        .select_from(SaleItem)
        .join(Order, Order.id == SaleItem.order_id)
        .join(Product, Product.id == SaleItem.product_id)
        .outerjoin(
            ProductCategory,
            ProductCategory.id == Product.category_id,
        )
        .where(
            and_(
                *base_order_filters,
                SaleItem.organization_id == current_user.organization_id,
                Product.organization_id == current_user.organization_id,
            )
        )
        .group_by(ProductCategory.name)
    )

    cat_rows = db.execute(cat_stmt).all()

    categories = [
        {
            "category": row.category_name or "Uncategorized",
            "revenue": float(row.revenue or 0),
        }
        for row in cat_rows
    ]

    payment_date_filter = _branch_timestamp_condition(
        db=db,
        organization_id=current_user.organization_id,
        target_branch_id=target_branch_id,
        branch_column=Payment.branch_id,
        timestamp_column=Payment.confirmed_at,
        from_date=from_date,
        to_date=to_date,
    )

    payment_filters = [
        Payment.organization_id == current_user.organization_id,
        Payment.status == PaymentStatus.CONFIRMED,
        Payment.confirmed_at.is_not(None),
        payment_date_filter,
    ]

    pay_stmt = (
        select(
            Payment.method.label("method"),
            func.coalesce(
                func.sum(Payment.amount),
                0,
            ).label("amount"),
            func.coalesce(
                func.sum(Payment.change_given),
                0,
            ).label("change_given"),
            func.count(Payment.id).label("count"),
        )
        .where(and_(*payment_filters))
        .group_by(Payment.method)
    )

    pay_rows = db.execute(pay_stmt).all()

    payment_methods = []
    for row in pay_rows:
        gross = Decimal(row.amount or 0)
        change = Decimal(row.change_given or 0)
        net = gross - change if row.method == PaymentMethod.CASH else gross
        payment_methods.append(
            {
                "method": (
                    row.method.value
                    if hasattr(row.method, "value")
                    else str(row.method)
                ),
                "amount": float(net),
                "count": row.count,
            }
        )

    cashier_stmt = (
        select(
            User.id.label("cashier_id"),
            User.full_name.label("cashier_name"),
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).label("revenue"),
            func.count(Order.id).label("orders_count"),
        )
        .join(User, User.id == Order.cashier_id)
        .where(
            and_(
                *base_order_filters,
                User.organization_id == current_user.organization_id,
            )
        )
        .group_by(User.id, User.full_name)
        .order_by(
            func.coalesce(
                func.sum(Order.subtotal - Order.discount_total),
                0,
            ).desc()
        )
    )

    cashier_rows = db.execute(cashier_stmt).all()

    cashiers = [
        {
            "user_id": str(row.cashier_id),
            "cashier": row.cashier_name or "Unknown",
            "revenue": float(row.revenue or 0),
            "orders": row.orders_count,
        }
        for row in cashier_rows
    ]

    return {
        "categories": categories,
        "payment_methods": payment_methods,
        "cashiers": cashiers,
    }