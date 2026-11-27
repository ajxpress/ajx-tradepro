"""Held-order persistence for POS.

Save an unfinished cart, list/retrieve/resume it, mutate its lines, and
discard it. Held orders are stored as ``Order`` rows with
``status = OrderStatus.DRAFT``. They never touch stock, never create
payments, never appear on receipts, and cannot be paid until they have been
loaded into the cart and re-checked out through the normal POS flow.

This module deliberately reuses every pricing primitive from
``app.services.pricing``. It contains no alternate pricing logic.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.customer import Customer
from app.models.enums import OrderStatus, PriceType, Role, SerialStatus
from app.models.order import Order, SaleItem
from app.models.organization import Organization
from app.models.product import Product
from app.models.product_barcode import ProductBarcode
from app.models.product_price_tier import ProductPriceTier
from app.models.serial_number import SerialNumber
from app.models.user import User
from app.schemas.pos import DiscountSpec
from app.services.costing import CostingService
from app.services.order_number import OrderNumberService
from app.services.pricing import (
    MONEY,
    allocate_discount,
    calculate_discount,
    money,
    price_for_quantity,
    role_discount_limit,
)

router = APIRouter(prefix="/pos/held", tags=["pos-held"])

DEFAULT_HOLD_TTL_HOURS = 24
POS_ROLES = {Role.OWNER, Role.MANAGER, Role.CASHIER}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------
class HeldItemInput(BaseModel):
    product_id: Optional[UUID] = None
    barcode: Optional[str] = None
    tier_id: UUID
    quantity: Decimal = Field(..., gt=0)
    serial_number: Optional[str] = None
    discount: Optional[DiscountSpec] = None


class HoldRequest(BaseModel):
    """Persist the current cart as a held order.

    ``cart_session_id`` scopes the hold to the POS cart that produced it so
    re-holding the same cart is idempotent. Passing a ``customer_id`` or
    ``note`` is optional.
    """

    cart_session_id: str = Field(..., min_length=1, max_length=80)
    customer_id: Optional[UUID] = None
    price_type: PriceType = PriceType.RETAIL
    order_discount: Optional[DiscountSpec] = None
    note: Optional[str] = Field(None, max_length=500)
    items: List[HeldItemInput] = Field(..., min_length=1)


class PatchRequest(BaseModel):
    """Partial mutation of a held order.

    Any provided ``items`` list replaces the entire line set. Cashier edits
    are typically sent item-by-item from the UI, which the frontend does by
    fetching the current order, mutating its items, and posting the full
    updated list here. This keeps discount allocation and total computation
    on the server for the whole basket at once.
    """

    customer_id: Optional[UUID] = None
    price_type: Optional[PriceType] = None
    order_discount: Optional[DiscountSpec] = None
    note: Optional[str] = Field(None, max_length=500)
    items: Optional[List[HeldItemInput]] = None


class HeldLineOut(BaseModel):
    product_id: UUID
    product_name: str
    tier_id: Optional[UUID]
    tier_name: str
    price_type: PriceType
    quantity: Decimal
    unit_price: Decimal
    original_unit_price: Decimal
    final_unit_price: Decimal
    discount_amount: Decimal
    line_total: Decimal
    serial_number: Optional[str] = None

    class Config:
        from_attributes = True


class HeldOrderSummary(BaseModel):
    order_id: UUID
    order_code: Optional[str]
    held_at: Optional[datetime]
    hold_expires_at: Optional[datetime]
    customer_id: Optional[UUID]
    customer_name: Optional[str]
    item_count: int
    subtotal: Decimal
    discount_total: Decimal
    total: Decimal
    note: Optional[str]


class HeldOrderDetail(BaseModel):
    order_id: UUID
    order_code: Optional[str]
    held_at: Optional[datetime]
    hold_expires_at: Optional[datetime]
    customer_id: Optional[UUID]
    customer_name: Optional[str]
    price_type: PriceType
    note: Optional[str]
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    total: Decimal
    lines: List[HeldLineOut]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _require_pos_user(current_user: User) -> None:
    if current_user.role not in POS_ROLES:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    if not current_user.branch_id:
        raise HTTPException(status_code=400, detail="User must be assigned to a branch")


def _hold_ttl_hours(db: Session, org_id: UUID) -> int:
    org = db.get(Organization, org_id)
    if not org or not isinstance(org.settings, dict):
        return DEFAULT_HOLD_TTL_HOURS
    pos_cfg = org.settings.get("pos") or {}
    try:
        value = int(pos_cfg.get("held_order_ttl_hours", DEFAULT_HOLD_TTL_HOURS))
    except (TypeError, ValueError):
        return DEFAULT_HOLD_TTL_HOURS
    return max(1, min(value, 24 * 30))


def _release_reserved_serials(db: Session, order: Order) -> None:
    """Return any RESERVED serials to IN_STOCK. Mirrors cancel_unsettled_order()."""
    for sale_item in order.items:
        if not sale_item.serial_number_id:
            continue
        serial = db.get(SerialNumber, sale_item.serial_number_id)
        if serial and serial.status == SerialStatus.RESERVED and serial.sale_item_id == sale_item.id:
            serial.status = SerialStatus.IN_STOCK
            serial.sale_item_id = None
            serial.warranty_start_date = None
            serial.warranty_end_date = None


def _expire_stale_holds(db: Session, org_id: UUID, cashier_id: UUID) -> None:
    """Mark expired DRAFT holds as CANCELLED and release their serials.

    Idempotent. Scoped to the caller's org and cashier so it cannot touch
    another cashier's holds. Cheap enough to call on every list/hold request.
    """
    now = datetime.now(timezone.utc)
    stale = db.execute(
        select(Order)
        .where(
            Order.organization_id == org_id,
            Order.cashier_id == cashier_id,
            Order.status == OrderStatus.DRAFT,
            Order.hold_expires_at.is_not(None),
            Order.hold_expires_at < now,
        )
        .with_for_update()
    ).scalars().all()
    if not stale:
        return
    for order in stale:
        _release_reserved_serials(db, order)
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = now
        order.cancelled_by_user_id = cashier_id
        order.cancelled_reason = "Held order expired"
    db.commit()


def _resolve_product(db: Session, org_id: UUID, line: HeldItemInput) -> Product:
    if line.product_id:
        product = db.get(Product, line.product_id)
    elif line.barcode:
        bc = db.execute(
            select(ProductBarcode).where(
                ProductBarcode.organization_id == org_id,
                ProductBarcode.barcode == line.barcode,
            )
        ).scalar_one_or_none()
        product = db.get(Product, bc.product_id) if bc else None
    else:
        raise HTTPException(status_code=422, detail="Each line requires product_id or barcode")
    if not product or product.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def _resolve_tier(db: Session, org_id: UUID, product_id: UUID, tier_id: UUID) -> ProductPriceTier:
    tier = db.execute(
        select(ProductPriceTier).where(
            ProductPriceTier.id == tier_id,
            ProductPriceTier.organization_id == org_id,
            ProductPriceTier.product_id == product_id,
            ProductPriceTier.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if not tier:
        raise HTTPException(status_code=400, detail="Invalid price tier for this product")
    return tier


def _prepare_lines(
    db: Session,
    *,
    org_id: UUID,
    payload_items: List[HeldItemInput],
    price_type: PriceType,
    order_discount: Optional[DiscountSpec],
    existing_order: Optional[Order],
) -> tuple[list[dict], Decimal, Decimal, list[Decimal], Decimal]:
    """Resolve products, prices, discounts, cogs, and serials for a cart.

    Returns ``(prepared, subtotal, item_discount_total, order_discount_alloc,
    order_discount_amount)``. No DB writes here — the caller decides whether
    to build a new order or mutate an existing one.
    """
    prepared: list[dict] = []
    subtotal = Decimal("0.00")
    item_discount_total = Decimal("0.00")

    for line in payload_items:
        product = _resolve_product(db, org_id, line)
        tier = _resolve_tier(db, org_id, product.id, line.tier_id)

        base_qty = line.quantity * tier.base_unit_quantity

        if (
            price_type == PriceType.WHOLESALE
            and product.minimum_wholesale_quantity is not None
            and base_qty < product.minimum_wholesale_quantity
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{product.name} requires at least {product.minimum_wholesale_quantity} "
                    "base units for wholesale pricing"
                ),
            )

        # NOTE: we deliberately do NOT check stock here. A held order can be
        # created even if stock is momentarily insufficient, because holding
        # does not reserve stock. Stock is checked at real checkout.
        try:
            original_unit_price = price_for_quantity(tier, price_type, line.quantity)
            line_gross = money(line.quantity * original_unit_price)
            item_discount = calculate_discount(line_gross, line.discount)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        cost_snapshot = CostingService.snapshot_for_sale(db, product.id)
        line_cogs = money(base_qty * cost_snapshot)

        serial_id: Optional[UUID] = None
        serial_obj: Optional[SerialNumber] = None
        if product.is_serialized:
            sn = line.serial_number
            if not sn:
                raise HTTPException(status_code=400, detail=f"Serial number required for {product.name}")
            serial_obj = db.execute(
                select(SerialNumber)
                .where(
                    SerialNumber.organization_id == org_id,
                    SerialNumber.serial_number == sn,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if not serial_obj:
                raise HTTPException(status_code=404, detail=f"Serial {sn} not found")

            # A serial is either free, or already reserved by *this same* held
            # order (re-hold / patch case). Any other holder blocks the line.
            already_ours = (
                existing_order is not None
                and serial_obj.status == SerialStatus.RESERVED
                and serial_obj.sale_item_id is not None
                and any(
                    si.serial_number_id == serial_obj.id for si in existing_order.items
                )
            )
            if serial_obj.status != SerialStatus.IN_STOCK and not already_ours:
                raise HTTPException(
                    status_code=400,
                    detail=f"Serial {sn} not available (status: {serial_obj.status.value})",
                )
            serial_id = serial_obj.id

        today = datetime.now(timezone.utc).date()
        warranty_end = None
        if product.warranty_period_days and product.warranty_period_days > 0:
            warranty_end = today + timedelta(days=product.warranty_period_days)

        prepared.append(
            {
                "product": product,
                "tier": tier,
                "quantity": line.quantity,
                "base_qty": base_qty,
                "gross": line_gross,
                "item_discount": item_discount,
                "net_before_order_discount": line_gross - item_discount,
                "cost_snapshot": cost_snapshot,
                "line_cogs": line_cogs,
                "serial_id": serial_id,
                "serial_obj": serial_obj,
                "warranty_end": warranty_end,
                "today": today,
                "original_unit_price": original_unit_price,
            }
        )
        subtotal += line_gross
        item_discount_total += item_discount

    net_before_order_discount = subtotal - item_discount_total
    try:
        order_discount_amount = calculate_discount(net_before_order_discount, order_discount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    allocations = allocate_discount(
        order_discount_amount,
        (line["net_before_order_discount"] for line in prepared),
    )
    return prepared, subtotal, item_discount_total, allocations, order_discount_amount


def _write_lines(
    db: Session,
    *,
    order: Order,
    prepared: list[dict],
    order_discount_allocations: list[Decimal],
    price_type: PriceType,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """Replace the order's SaleItem rows. Returns (tax, cogs, gross_profit, total)."""
    # Cascade delete-orphan on ``Order.items`` handles removal.
    order.items.clear()
    db.flush()

    total_tax = Decimal("0.00")
    total_cogs = Decimal("0.00")
    total_discount = Decimal("0.00")

    for prep, order_discount in zip(prepared, order_discount_allocations):
        product = prep["product"]
        tier = prep["tier"]
        line_discount = prep["item_discount"] + order_discount
        line_total = money(prep["gross"] - line_discount)
        final_unit_price = (line_total / prep["quantity"]).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        line_tax = money(line_total * product.tax_rate)
        line_profit = line_total - prep["line_cogs"]

        sale_item = SaleItem(
            organization_id=order.organization_id,
            order_id=order.id,
            product_id=product.id,
            tier_id=tier.id,
            tier_name_snapshot=tier.tier_name,
            price_type_snapshot=price_type.value,
            base_unit_quantity=prep["base_qty"],
            quantity_sold=prep["quantity"],
            unit_price=final_unit_price.quantize(MONEY, rounding=ROUND_HALF_UP),
            original_unit_price=prep["original_unit_price"],
            final_unit_price=final_unit_price,
            line_total=line_total,
            cost_per_base_unit_snapshot=prep["cost_snapshot"],
            line_cogs=prep["line_cogs"],
            line_profit=line_profit,
            discount_amount=line_discount,
            tax_amount=line_tax,
            serial_number_id=prep["serial_id"],
            warranty_start_date=prep["today"] if prep["warranty_end"] else None,
            warranty_end_date=prep["warranty_end"],
            warranty_terms=(
                f"{product.warranty_period_days} days manufacturer warranty"
                if product.warranty_period_days
                else None
            ),
        )
        db.add(sale_item)
        db.flush()

        if prep["serial_obj"]:
            prep["serial_obj"].status = SerialStatus.RESERVED
            prep["serial_obj"].sale_item_id = sale_item.id

        total_tax += line_tax
        total_cogs += prep["line_cogs"]
        total_discount += line_discount

    subtotal = sum((prep["gross"] for prep in prepared), Decimal("0.00"))
    total = money(subtotal - total_discount + total_tax)
    gross_profit = subtotal - total_discount - total_cogs

    return total_tax, total_cogs, gross_profit, total


def _load_owned_draft(
    db: Session,
    *,
    order_id: UUID,
    current_user: User,
) -> Order:
    """Load a DRAFT order owned by the current cashier in the current org.

    Returns 404 for missing, wrong org, wrong cashier, wrong branch, or
    non-DRAFT. Returning 404 (not 403) prevents existence leaking.
    """
    order = db.execute(
        select(Order)
        .where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
            Order.cashier_id == current_user.id,
            Order.branch_id == current_user.branch_id,
            Order.status == OrderStatus.DRAFT,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Held order not found")
    return order


def _customer_name(db: Session, org_id: UUID, customer_id: Optional[UUID]) -> Optional[str]:
    if not customer_id:
        return None
    customer = db.execute(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == org_id,
        )
    ).scalar_one_or_none()
    return customer.name if customer else None


def _detail_payload(db: Session, order: Order) -> HeldOrderDetail:
    lines: list[HeldLineOut] = []
    for item in order.items:
        product = db.get(Product, item.product_id)
        serial = db.get(SerialNumber, item.serial_number_id) if item.serial_number_id else None
        lines.append(
            HeldLineOut(
                product_id=item.product_id,
                product_name=product.name if product else "Unknown",
                tier_id=item.tier_id,
                tier_name=item.tier_name_snapshot,
                price_type=PriceType(item.price_type_snapshot),
                quantity=item.quantity_sold,
                unit_price=item.unit_price,
                original_unit_price=item.original_unit_price,
                final_unit_price=item.final_unit_price,
                discount_amount=item.discount_amount,
                line_total=item.line_total,
                serial_number=serial.serial_number if serial else None,
            )
        )

    # Reconstruct the effective price_type for the whole order. All lines in a
    # held order share one price_type (set at hold time). We read the first.
    price_type = (
        PriceType(order.items[0].price_type_snapshot)
        if order.items
        else PriceType.RETAIL
    )

    return HeldOrderDetail(
        order_id=order.id,
        order_code=order.order_code,
        held_at=order.held_at,
        hold_expires_at=order.hold_expires_at,
        customer_id=order.customer_id,
        customer_name=_customer_name(db, order.organization_id, order.customer_id),
        price_type=price_type,
        note=order.notes,
        subtotal=order.subtotal,
        discount_total=order.discount_total,
        tax_total=order.tax_total,
        total=order.total,
        lines=lines,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.post("", response_model=HeldOrderDetail, status_code=201)
def save_held_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: HoldRequest,
) -> HeldOrderDetail:
    """Persist the current cart as a held (DRAFT) order.

    If a DRAFT already exists for the same cashier and branch, its lines are
    replaced. This guarantees that resuming and re-holding a cart updates the
    existing order rather than generating a duplicate with a new order number.
    """
    _require_pos_user(current_user)
    _expire_stale_holds(db, current_user.organization_id, current_user.id)

    if payload.customer_id:
        customer = db.execute(
            select(Customer).where(
                Customer.id == payload.customer_id,
                Customer.organization_id == current_user.organization_id,
            )
        ).scalar_one_or_none()
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")

    # FIX: Find the existing draft for this cashier in this branch.
    # If they are reholding a resumed order, update it instead of creating a new one.
    existing = db.execute(
        select(Order)
        .where(
            Order.organization_id == current_user.organization_id,
            Order.cashier_id == current_user.id,
            Order.branch_id == current_user.branch_id,
            Order.status == OrderStatus.DRAFT,
        )
        .order_by(Order.created_at.desc())
        .with_for_update()
    ).scalars().first()

    prepared, subtotal, item_discount_total, allocations, order_discount_amount = _prepare_lines(
        db,
        org_id=current_user.organization_id,
        payload_items=payload.items,
        price_type=payload.price_type,
        order_discount=payload.order_discount,
        existing_order=existing,
    )

    now = datetime.now(timezone.utc)
    ttl = _hold_ttl_hours(db, current_user.organization_id)
    expires = now + timedelta(hours=ttl)

    if existing:
        order = existing
        # Release serials that are no longer part of the new line set before
        # rebuilding lines. New lines will re-reserve.
        _release_reserved_serials(db, order)
        order.customer_id = payload.customer_id
        order.notes = payload.note
        order.held_at = now
        order.hold_expires_at = expires
    else:
        order = Order(
            organization_id=current_user.organization_id,
            branch_id=current_user.branch_id,
            customer_id=payload.customer_id,
            cashier_id=current_user.id,
            cart_session_id=payload.cart_session_id,
            order_code=OrderNumberService.next_order_code(db, current_user.organization_id),
            status=OrderStatus.DRAFT,
            cost_method_used="WEIGHTED_AVERAGE",
            held_at=now,
            hold_expires_at=expires,
            notes=payload.note,
        )
        db.add(order)
        db.flush()

    tax_total, total_cogs, gross_profit, total = _write_lines(
        db,
        order=order,
        prepared=prepared,
        order_discount_allocations=allocations,
        price_type=payload.price_type,
    )

    order.subtotal = subtotal
    order.discount_total = item_discount_total + order_discount_amount
    order.tax_total = tax_total
    order.total = total
    order.total_cogs = total_cogs
    order.gross_profit = gross_profit

    db.commit()
    db.refresh(order)
    return _detail_payload(db, order)


@router.get("", response_model=List[HeldOrderSummary])
def list_held_orders(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    include_expired: bool = Query(False),
) -> List[HeldOrderSummary]:
    """List the current cashier's held orders for the current branch.

    Expired holds are swept first. ``include_expired=true`` returns rows whose
    ``hold_expires_at`` has passed but which have not yet been swept — used
    only for diagnostic UIs. Normal cashier UIs should leave it False.
    """
    _require_pos_user(current_user)
    _expire_stale_holds(db, current_user.organization_id, current_user.id)

    stmt = (
        select(Order)
        .where(
            Order.organization_id == current_user.organization_id,
            Order.cashier_id == current_user.id,
            Order.branch_id == current_user.branch_id,
            Order.status == OrderStatus.DRAFT,
        )
        .order_by(Order.held_at.desc().nullslast(), Order.created_at.desc())
    )
    if not include_expired:
        now = datetime.now(timezone.utc)
        stmt = stmt.where(
            (Order.hold_expires_at.is_(None)) | (Order.hold_expires_at >= now)
        )

    orders = db.execute(stmt).scalars().all()

    out: list[HeldOrderSummary] = []
    for order in orders:
        item_count = sum(1 for _ in order.items)
        out.append(
            HeldOrderSummary(
                order_id=order.id,
                order_code=order.order_code,
                held_at=order.held_at,
                hold_expires_at=order.hold_expires_at,
                customer_id=order.customer_id,
                customer_name=_customer_name(db, current_user.organization_id, order.customer_id),
                item_count=item_count,
                subtotal=order.subtotal,
                discount_total=order.discount_total,
                total=order.total,
                note=order.notes,
            )
        )
    return out


@router.get("/{order_id}", response_model=HeldOrderDetail)
def get_held_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
) -> HeldOrderDetail:
    _require_pos_user(current_user)
    order = _load_owned_draft(db, order_id=order_id, current_user=current_user)
    return _detail_payload(db, order)


@router.patch("/{order_id}", response_model=HeldOrderDetail)
def patch_held_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
    payload: PatchRequest,
) -> HeldOrderDetail:
    """Mutate a held order.

    - ``items`` (when provided) replaces the entire line set.
    - ``customer_id``, ``price_type``, ``order_discount``, ``note`` update
      their respective fields. ``price_type`` and ``order_discount`` trigger
      a re-price of the whole cart using the same pricing primitives as
      checkout.
    """
    _require_pos_user(current_user)
    _expire_stale_holds(db, current_user.organization_id, current_user.id)
    order = _load_owned_draft(db, order_id=order_id, current_user=current_user)

    if payload.customer_id is not None:
        customer = db.execute(
            select(Customer).where(
                Customer.id == payload.customer_id,
                Customer.organization_id == current_user.organization_id,
            )
        ).scalar_one_or_none()
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")
        order.customer_id = payload.customer_id

    if payload.note is not None:
        order.notes = payload.note

    effective_price_type = payload.price_type or (
        PriceType(order.items[0].price_type_snapshot) if order.items else PriceType.RETAIL
    )

    # Rebuild items whenever items or price_type or order_discount changed.
    needs_rebuild = (
        payload.items is not None
        or payload.price_type is not None
        or payload.order_discount is not None
    )

    if needs_rebuild:
        if payload.items is not None:
            items_in = payload.items
        else:
            # Reconstruct current items as input for a re-price.
            items_in = [
                HeldItemInput(
                    product_id=item.product_id,
                    tier_id=item.tier_id,
                    quantity=item.quantity_sold,
                    serial_number=(
                        db.get(SerialNumber, item.serial_number_id).serial_number
                        if item.serial_number_id
                        else None
                    ),
                )
                for item in order.items
                if item.tier_id is not None
            ]
            if not items_in:
                raise HTTPException(status_code=400, detail="Held order has no items to re-price")

        _release_reserved_serials(db, order)
        prepared, subtotal, item_discount_total, allocations, order_discount_amount = _prepare_lines(
            db,
            org_id=current_user.organization_id,
            payload_items=items_in,
            price_type=effective_price_type,
            order_discount=payload.order_discount,
            existing_order=order,
        )
        tax_total, total_cogs, gross_profit, total = _write_lines(
            db,
            order=order,
            prepared=prepared,
            order_discount_allocations=allocations,
            price_type=effective_price_type,
        )
        order.subtotal = subtotal
        order.discount_total = item_discount_total + order_discount_amount
        order.tax_total = tax_total
        order.total = total
        order.total_cogs = total_cogs
        order.gross_profit = gross_profit

        # Refresh expiry on mutation so an actively edited hold does not
        # expire out from under the cashier.
        now = datetime.now(timezone.utc)
        ttl = _hold_ttl_hours(db, current_user.organization_id)
        order.held_at = now
        order.hold_expires_at = now + timedelta(hours=ttl)

    db.commit()
    db.refresh(order)
    return _detail_payload(db, order)


@router.post("/{order_id}/resume", response_model=HeldOrderDetail)
def resume_held_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
) -> HeldOrderDetail:
    """Load a held order into the cart for the cashier to continue.

    This endpoint does NOT change the order's status. It returns the stored
    snapshot so the frontend can populate its cart. The cashier then calls
    the existing ``POST /pos/checkout`` to convert the cart into a real sale.
    Keeping resume read-only preserves the existing DRAFT → PENDING_PAYMENT →
    PAID lifecycle.
    """
    _require_pos_user(current_user)
    order = _load_owned_draft(db, order_id=order_id, current_user=current_user)
    return _detail_payload(db, order)


@router.delete("/{order_id}", status_code=204, response_class=Response)
def discard_held_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
) -> Response:
    """Soft-cancel a held order and release any reserved serials."""
    _require_pos_user(current_user)
    order = _load_owned_draft(db, order_id=order_id, current_user=current_user)
    _release_reserved_serials(db, order)
    now = datetime.now(timezone.utc)
    order.status = OrderStatus.CANCELLED
    order.cancelled_at = now
    order.cancelled_by_user_id = current_user.id
    order.cancelled_reason = "Held order discarded"
    db.commit()
    return Response(status_code=204)