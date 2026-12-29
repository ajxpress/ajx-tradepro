from __future__ import annotations

import math
import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlsplit
from uuid import UUID
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.api import deps
from app.api.deps import get_client_ip, get_user_agent
from app.core.config import settings as app_settings
from app.core.permissions import require_permission
from app.core import mpesa_config
from app.core.security import verify_password
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.customer import Customer
from app.models.enums import (
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    Role,
    SerialStatus,
)
# Changed from MpesaTransaction to MpesaAttempt (M1)
from app.models.mpesa_attempt import MpesaAttempt
from app.models.order import Order, SaleItem
from app.models.organization import Organization
from app.models.payment import Payment, PaymentAllocation
from app.models.product import Product
from app.models.product_barcode import ProductBarcode
from app.models.product_price_tier import ProductPriceTier
from app.models.serial_number import SerialNumber
from app.models.user import User
from app.schemas.pos import (
    CheckoutRequest,
    CheckoutResponse,
    DiscountApprovalRequest,
    PaymentRequest,
    PaymentResponse,
    ReceiptLine,
    ReceiptResponse,
)
from app.services.audit import log_audit
from app.services.costing import CostingService
from app.services.mpesa import DarajaClient, normalize_phone, MpesaError
from app.services.order_number import OrderNumberService
from app.services.pricing import (
    MONEY,
    allocate_discount,
    calculate_discount,
    money,
    price_for_quantity,
    role_discount_limit,
)
from app.services.stock import StockService

router = APIRouter(prefix="/pos", tags=["pos"])


def _get_org_mpesa_settings(db: Session, org_id) -> dict:
    """Extract M-Pesa settings from organization.settings JSONB."""
    org = db.get(Organization, org_id)
    if not org:
        return {}
    return dict(org.settings or {})


def _finalize_serialized_items(db: Session, sale_items: list[SaleItem]) -> None:
    for sale_item in sale_items:
        if not sale_item.serial_number_id:
            continue
        serial = db.get(SerialNumber, sale_item.serial_number_id)
        if serial:
            serial.sale_item_id = sale_item.id
            serial.status = SerialStatus.SOLD
            serial.warranty_start_date = sale_item.warranty_start_date
            serial.warranty_end_date = sale_item.warranty_end_date


@router.post("/checkout", response_model=CheckoutResponse)
def checkout(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("create_order")),
    payload: CheckoutRequest,
) -> CheckoutResponse:
    """Create an order using catalog prices and server-calculated discounts."""
    if not current_user.branch_id:
        raise HTTPException(status_code=400, detail="User must be assigned to a branch")

    # Phase 4B: link order to current cashier's shift (if any)
    from app.services.cashier_shift import get_current_shift
    current_shift = get_current_shift(
        db, user_id=current_user.id, branch_id=current_user.branch_id
    )

    if not hasattr(payload, "items") or not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    if payload.order_discount is not None and payload.discount_total != 0:
        raise HTTPException(status_code=422, detail="Use either order_discount or legacy discount_total, not both")

    prepared_lines = []
    subtotal = Decimal("0.00")
    item_discount_total = Decimal("0.00")
    for line in payload.items:
        product = None
        if line.product_id:
            product = db.get(Product, line.product_id)
        elif line.barcode:
            bc = db.execute(
                select(ProductBarcode).where(
                    ProductBarcode.organization_id == current_user.organization_id,
                    ProductBarcode.barcode == line.barcode,
                )
            ).scalar_one_or_none()
            if bc:
                product = db.get(Product, bc.product_id)

        # BRANCH ISOLATION: Ensure product belongs to the user's branch!
        if not product or product.organization_id != current_user.organization_id or product.branch_id != current_user.branch_id:
            raise HTTPException(status_code=404, detail=f"Product not found or not available in your branch for line {line}")

        tier = db.execute(
            select(ProductPriceTier).where(
                ProductPriceTier.id == line.tier_id,
                ProductPriceTier.organization_id == current_user.organization_id,
                ProductPriceTier.product_id == product.id,
                ProductPriceTier.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if not tier:
            raise HTTPException(status_code=400, detail=f"Invalid tier for product {product.name}")

        # FIX: Resolve per-line price_type ONCE, before any checks
        line_price_type = line.price_type or payload.price_type

        base_qty = line.quantity * tier.base_unit_quantity

        # FIX: Use line_price_type (previously referenced before assignment)
        if (
            line_price_type.value == "WHOLESALE"
            and product.minimum_wholesale_quantity is not None
            and base_qty < product.minimum_wholesale_quantity
        ):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"{product.name} requires at least {product.minimum_wholesale_quantity} "
                    f"{product.base_unit.value if hasattr(product.base_unit, 'value') else product.base_unit} "
                    "for wholesale pricing"
                ),
            )
        if base_qty > product.stock_quantity_base_units:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.name}. Requested: {base_qty}, available: {product.stock_quantity_base_units}",
            )

        try:
            original_unit_price = price_for_quantity(tier, line_price_type, line.quantity)
            line_gross = money(line.quantity * original_unit_price)
            item_discount = calculate_discount(line_gross, line.discount)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        cost_snapshot = CostingService.snapshot_for_sale(db, product.id)
        line_cogs = money(base_qty * cost_snapshot)

        serial_id = None
        serial_obj = None
        if product.is_serialized:
            sn = line.serial_number
            if not sn:
                raise HTTPException(status_code=400, detail=f"Serial number required for {product.name}")
            serial_obj = db.execute(
                select(SerialNumber)
                .where(
                    SerialNumber.organization_id == current_user.organization_id,
                    SerialNumber.serial_number == sn,
                )
                .with_for_update()
            ).scalar_one_or_none()
            if not serial_obj:
                raise HTTPException(status_code=404, detail=f"Serial {sn} not found")
            if serial_obj.status != SerialStatus.IN_STOCK:
                raise HTTPException(status_code=400, detail=f"Serial {sn} not available (status: {serial_obj.status.value})")
            serial_id = serial_obj.id
            serial_obj.status = SerialStatus.RESERVED

        today = datetime.utcnow().date()
        warranty_end = None
        if product.warranty_period_days > 0:
            warranty_end = today + timedelta(days=product.warranty_period_days)

        prepared_lines.append(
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
                "line_price_type": line_price_type,  # <--- Save for SaleItem loop
            }
        )
        subtotal += line_gross
        item_discount_total += item_discount

    discount_spec = payload.order_discount
    if payload.discount_total > 0:
        discount_spec = type("LegacyDiscount", (), {"type": "FIXED", "value": payload.discount_total})()
    net_before_order_discount = subtotal - item_discount_total
    try:
        order_discount_amount = calculate_discount(net_before_order_discount, discount_spec)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    total_discount = item_discount_total + order_discount_amount
    order_discount_allocations = allocate_discount(
        order_discount_amount,
        (line["net_before_order_discount"] for line in prepared_lines),
    )

    org = db.get(Organization, current_user.organization_id)
    try:
        role_limit = role_discount_limit((org.settings or {}).get("discount_policy") if org else None, current_user.role)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Organization discount policy is invalid") from exc
    allowed_discount = money(subtotal * role_limit / Decimal("100"))
    requires_approval = total_discount > allowed_discount

    order_code = OrderNumberService.next_order_code(db, current_user.organization_id)
    order = Order(
        organization_id=current_user.organization_id,
        branch_id=current_user.branch_id,
        customer_id=payload.customer_id,
        cashier_id=current_user.id,
        cashier_shift_id=current_shift.id if current_shift else None,   # <-- NEW (Phase 4B)
        cart_session_id=payload.cart_session_id,
        order_code=order_code,
        status=OrderStatus.PENDING_APPROVAL if requires_approval else OrderStatus.PENDING_PAYMENT,
        cost_method_used="WEIGHTED_AVERAGE",
        subtotal=subtotal,
        discount_total=total_discount,
        tax_total=Decimal("0.00"),
        total=Decimal("0.00"),
        total_cogs=Decimal("0.00"),
        gross_profit=Decimal("0.00"),
    )
    db.add(order)
    db.flush()

    total_tax = Decimal("0.00")
    total_cogs = Decimal("0.00")
    for prepared, order_discount in zip(prepared_lines, order_discount_allocations):
        product = prepared["product"]
        tier = prepared["tier"]
        line_discount = prepared["item_discount"] + order_discount
        line_total = money(prepared["gross"] - line_discount)
        final_unit_price = (line_total / prepared["quantity"]).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        line_tax = money(line_total * product.tax_rate)
        line_profit = line_total - prepared["line_cogs"]

        # FIX: Use per-line price type from prepared_lines
        line_price_type = prepared["line_price_type"]

        sale_item = SaleItem(
            organization_id=current_user.organization_id,
            order_id=order.id,
            product_id=product.id,
            tier_id=tier.id,
            tier_name_snapshot=tier.tier_name,
            price_type_snapshot=line_price_type.value,  # <--- Use per-line
            base_unit_quantity=prepared["base_qty"],
            quantity_sold=prepared["quantity"],
            unit_price=final_unit_price.quantize(MONEY, rounding=ROUND_HALF_UP),
            original_unit_price=prepared["original_unit_price"],
            final_unit_price=final_unit_price,
            line_total=line_total,
            cost_per_base_unit_snapshot=prepared["cost_snapshot"],
            line_cogs=prepared["line_cogs"],
            line_profit=line_profit,
            discount_amount=line_discount,
            tax_amount=line_tax,
            serial_number_id=prepared["serial_id"],
            warranty_start_date=prepared["today"] if prepared["warranty_end"] else None,
            warranty_end_date=prepared["warranty_end"],
            warranty_terms=f"{product.warranty_period_days} days manufacturer warranty",
        )
        db.add(sale_item)
        db.flush()

        if prepared["serial_obj"]:
            prepared["serial_obj"].sale_item_id = sale_item.id

        total_tax += line_tax
        total_cogs += prepared["line_cogs"]

    order.tax_total = total_tax
    order.total = money(subtotal - total_discount + total_tax)
    order.total_cogs = total_cogs
    order.gross_profit = subtotal - total_discount - total_cogs

    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/approve-discount", response_model=CheckoutResponse)
def approve_order_discount(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("approve_discount")),
    order_id: UUID,
    payload: DiscountApprovalRequest,
) -> CheckoutResponse:
    """Require a different owner/manager to authenticate before approving a discount."""
    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=400, detail="Order does not require discount approval")

    approver = db.execute(
        select(User).where(
            User.organization_id == current_user.organization_id,
            User.email == payload.manager_email.strip().lower(),
            User.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if (
        not approver
        or approver.role not in [Role.OWNER, Role.MANAGER]
        or approver.id == order.cashier_id
        or not verify_password(payload.manager_password, approver.password_hash)
    ):
        raise HTTPException(status_code=403, detail="A different owner or manager must approve this discount")

    org = db.get(Organization, current_user.organization_id)
    try:
        approver_limit = role_discount_limit((org.settings or {}).get("discount_policy") if org else None, approver.role)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Organization discount policy is invalid") from exc
    allowed_discount = money(order.subtotal * approver_limit / Decimal("100"))
    if order.discount_total > allowed_discount:
        raise HTTPException(status_code=403, detail="Discount exceeds this approver's configured limit")

    order.status = OrderStatus.PENDING_PAYMENT
    order.discount_approved_by_user_id = approver.id
    order.discount_approved_at = datetime.now(timezone.utc)
    log_audit(
        db,
        action=AuditAction.DISCOUNT,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="Order",
        entity_id=str(order.id),
        description=f"Discount approved by {approver.full_name} on order {order.order_code}",
    )
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/cancel", response_model=CheckoutResponse)
def cancel_unsettled_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("cancel_order")),
    order_id: UUID,
) -> CheckoutResponse:
    order = db.execute(
        select(Order)
        .where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if current_user.role == Role.CASHIER and order.cashier_id != current_user.id:
        raise HTTPException(status_code=403, detail="Cashiers can only cancel their own orders")
    if order.status not in [OrderStatus.PENDING_APPROVAL, OrderStatus.PENDING_PAYMENT]:
        raise HTTPException(status_code=400, detail=f"Order is {order.status.value}, cannot cancel")

    confirmed_payment = db.execute(
        select(Payment.id)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(
            PaymentAllocation.order_id == order.id,
            Payment.status == PaymentStatus.CONFIRMED,
        )
        .limit(1)
    ).scalar_one_or_none()
    if confirmed_payment:
        raise HTTPException(status_code=409, detail="An order with confirmed payments cannot be cancelled")

    pending_mpesa = db.execute(
        select(MpesaTransaction.id)
        .where(MpesaTransaction.order_id == order.id, MpesaTransaction.status == "PENDING")
        .limit(1)
        .with_for_update()
    ).scalar_one_or_none()
    if pending_mpesa:
        raise HTTPException(status_code=409, detail="Wait for the pending M-Pesa request to resolve before cancelling")

    for sale_item in order.items:
        if not sale_item.serial_number_id:
            continue
        serial = db.get(SerialNumber, sale_item.serial_number_id)
        if serial and serial.status == SerialStatus.RESERVED and serial.sale_item_id == sale_item.id:
            serial.status = SerialStatus.IN_STOCK
            serial.sale_item_id = None
            serial.warranty_start_date = None
            serial.warranty_end_date = None

    order.status = OrderStatus.CANCELLED
    order.cancelled_at = datetime.now(timezone.utc)
    order.cancelled_by_user_id = current_user.id
    order.cancelled_reason = "Cancelled before payment settlement"
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/pay", response_model=PaymentResponse)
def pay_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("take_payment")),
    order_id: UUID,
    payload: PaymentRequest,
) -> PaymentResponse:
    """
    Pay for an order.
    - CASH: instantly confirms + fires StockService.record_sale()
    - ON_ACCOUNT: validates customer credit limit, updates balance, deducts stock
    - MPESA: creates INITIATED payment, waits for callback
    """
    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Phase 4B: backfill the shift link if it's missing (safe for old orders)
    if order.cashier_shift_id is None:
        from app.services.cashier_shift import get_current_shift
        current_shift = get_current_shift(
            db, user_id=current_user.id, branch_id=order.branch_id
        )
        if current_shift:
            order.cashier_shift_id = current_shift.id

    manual_mpesa_reference = None
    payment_idempotency_key = payload.idempotency_key
    if payload.method == PaymentMethod.MPESA:
        manual_mpesa_reference = (payload.payment_reference or "").strip().upper()
        if not manual_mpesa_reference:
            raise HTTPException(status_code=422, detail="Use the M-Pesa STK Push endpoint or provide a payment reference")
        key_source = f"{current_user.organization_id}:{manual_mpesa_reference}".encode("utf-8")
        payment_idempotency_key = f"mpesa-{hashlib.sha256(key_source).hexdigest()}"

    existing = db.execute(
        select(Payment).where(
            Payment.organization_id == current_user.organization_id,
            Payment.idempotency_key == payment_idempotency_key,
        )
    ).scalar_one_or_none()
    if existing:
        allocation_order_id = db.execute(
            select(PaymentAllocation.order_id).where(PaymentAllocation.payment_id == existing.id)
        ).scalar_one_or_none()
        if allocation_order_id != order.id:
            raise HTTPException(status_code=409, detail="Idempotency key is already associated with another order")
        return PaymentResponse(
            payment_id=existing.id,
            status=existing.status.value,
            amount=existing.amount,
            change_given=existing.change_given,
            payment_reference=existing.payment_reference,
        )

    if order.status not in [OrderStatus.PENDING_PAYMENT, OrderStatus.PARTIALLY_PAID]:
        raise HTTPException(status_code=400, detail=f"Order is {order.status.value}, cannot pay")

    paid_before = Decimal(
        db.execute(
            select(func.coalesce(func.sum(PaymentAllocation.amount_allocated), 0))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.order_id == order.id,
                Payment.status == PaymentStatus.CONFIRMED,
            )
        ).scalar() or 0
    )
    remaining = max(Decimal("0.00"), order.total - paid_before)
    if remaining <= 0:
        raise HTTPException(status_code=400, detail="Order is already fully paid")

    change = Decimal("0")
    allocation_amount = min(payload.amount, remaining)
    customer = None
    if manual_mpesa_reference and payload.amount > remaining:
        raise HTTPException(status_code=400, detail="M-Pesa payment cannot exceed the remaining order balance")

    if payload.method == PaymentMethod.ON_ACCOUNT:
        if not order.customer_id:
            raise HTTPException(
                status_code=400,
                detail="Credit sales require a customer. Please select a customer first.",
            )

        customer = db.execute(
            select(Customer)
            .where(
                Customer.id == order.customer_id,
                Customer.organization_id == current_user.organization_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if not customer or customer.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Customer not found")

        if not customer.is_active:
            raise HTTPException(status_code=400, detail="Customer account is inactive")

        new_balance = customer.store_credit_balance + allocation_amount
        if new_balance > customer.credit_limit:
            available = customer.credit_limit - customer.store_credit_balance
            raise HTTPException(
                status_code=400,
                detail=f"Credit limit exceeded. Available: KES {available:.2f}, Requested: KES {allocation_amount:.2f}",
            )

        payload.amount = allocation_amount

    elif payload.method == PaymentMethod.CASH:
        change = max(Decimal("0.00"), payload.amount - remaining)

    payment = Payment(
        organization_id=current_user.organization_id,
        branch_id=order.branch_id,
        method=payload.method,
        status=PaymentStatus.CONFIRMED if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT] or manual_mpesa_reference else PaymentStatus.INITIATED,
        amount=payload.amount,
        change_given=change,
        payment_reference=manual_mpesa_reference or payload.payment_reference,
        # NEW: channel detail drives multi-channel reconciliation
        # (TILL / PAYBILL / POCHI etc). Falls back to None for old clients.
        payment_method_detail=getattr(payload, "payment_method_detail", None),
        idempotency_key=payment_idempotency_key,
        actor_user_id=current_user.id,
        confirmed_at=datetime.now(timezone.utc) if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT] or manual_mpesa_reference else None,
    )
    db.add(payment)
    db.flush()

    alloc = PaymentAllocation(
        organization_id=current_user.organization_id,
        payment_id=payment.id,
        order_id=order.id,
        amount_allocated=allocation_amount,
    )
    db.add(alloc)

    if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT] or manual_mpesa_reference:
        if payload.method == PaymentMethod.ON_ACCOUNT and customer:
            customer.store_credit_balance = customer.store_credit_balance + allocation_amount

        if paid_before + allocation_amount >= order.total:
            StockService.record_sale(
                db=db,
                organization_id=current_user.organization_id,
                branch_id=order.branch_id,
                order=order,
                sale_items=order.items,
                actor_user_id=current_user.id,
            )
            _finalize_serialized_items(db, order.items)
            order.status = OrderStatus.PAID
            order.payment_confirmed_at = datetime.now(timezone.utc)
        else:
            order.status = OrderStatus.PARTIALLY_PAID

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.execute(
            select(Payment).where(
                Payment.organization_id == current_user.organization_id,
                Payment.idempotency_key == payment_idempotency_key,
            )
        ).scalar_one_or_none()
        if not existing:
            raise
        allocation_order_id = db.execute(
            select(PaymentAllocation.order_id).where(PaymentAllocation.payment_id == existing.id)
        ).scalar_one_or_none()
        if allocation_order_id != order_id:
            raise HTTPException(status_code=409, detail="Idempotency key is already associated with another order")
        return PaymentResponse(
            payment_id=existing.id,
            status=existing.status.value,
            amount=existing.amount,
            change_given=existing.change_given,
            payment_reference=existing.payment_reference,
        )

    return PaymentResponse(
        payment_id=payment.id,
        status=payment.status.value,
        amount=payment.amount,
        change_given=payment.change_given,
        payment_reference=payment.payment_reference,
    )


@router.get("/orders/{order_id}/receipt", response_model=ReceiptResponse)
def get_receipt(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
) -> ReceiptResponse:
    """Return a printable receipt JSON for a paid order."""
    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.PAID:
        raise HTTPException(status_code=400, detail="Order is not paid")

    branch = db.get(Branch, order.branch_id)
    cashier = db.get(User, order.cashier_id) if order.cashier_id else None
    org = db.get(Organization, order.organization_id)

    # Pull settings from BOTH org and branch
    org_settings = dict(org.settings or {}) if org else {}
    branch_settings = dict(branch.settings or {}) if branch else {}

    lines = []
    for item in order.items:
        product = db.get(Product, item.product_id)
        serial = db.get(SerialNumber, item.serial_number_id) if item.serial_number_id else None

        precision = 0
        if product and product.quantity_precision:
            precision = product.quantity_precision

        rounded_qty = Decimal(str(item.quantity_sold)).quantize(
            Decimal("1." + "0" * precision) if precision > 0 else Decimal("1")
        )

        lines.append(
            ReceiptLine(
                product_name=product.name if product else "Unknown",
                tier_name=item.tier_name_snapshot,
                quantity=rounded_qty,
                unit_price=item.unit_price,
                original_unit_price=item.original_unit_price,
                final_unit_price=item.final_unit_price,
                discount_amount=item.discount_amount,
                price_type=item.price_type_snapshot,
                line_total=item.line_total,
                serial_number=serial.serial_number if serial else None,
                warranty_until=item.warranty_end_date,
            )
        )

    payments = db.execute(
        select(Payment)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(
            PaymentAllocation.order_id == order.id,
            Payment.status == PaymentStatus.CONFIRMED,
        )
    ).scalars().all()

    total_paid = sum(
        (p.amount for p in payments if p.method != PaymentMethod.ON_ACCOUNT),
        Decimal("0"),
    )
    credit_charged = sum(
        (p.amount for p in payments if p.method == PaymentMethod.ON_ACCOUNT),
        Decimal("0"),
    )
    total_change = sum((p.change_given for p in payments), Decimal("0"))

    if len(payments) == 1:
        payment_method = payments[0].method.value
        payment_reference = payments[0].payment_reference
    elif len(payments) > 1:
        payment_method = " + ".join(sorted(set(p.method.value for p in payments)))
        refs = [p.payment_reference for p in payments if p.payment_reference]
        payment_reference = ", ".join(refs) if refs else None
    else:
        payment_method = "UNKNOWN"
        payment_reference = None

    return ReceiptResponse(
        organization_name=org.name if org else "AJX TRADEPRO",
        # Prefer branch specific contact info, fallback to org
        organization_phone=branch_settings.get("phone") or branch.phone or org_settings.get("phone"),
        organization_address=branch_settings.get("address") or branch.address or org_settings.get("address"),
        organization_tax_pin=org_settings.get("tax_pin"),
        branch_name=branch.name if branch else "Unknown",
        cashier_name=cashier.full_name if cashier else "Unknown",
        order_code=order.order_code,
        created_at=order.created_at,
        lines=lines,
        subtotal=order.subtotal,
        discount_total=order.discount_total,
        tax_total=order.tax_total,
        total=order.total,
        paid=total_paid,
        credit_charged=credit_charged,
        change=total_change,
        payment_method=payment_method,
        payment_reference=payment_reference,

        # New Receipt Settings fields
        header_text=branch_settings.get("header_text"),
        footer_text=branch_settings.get("footer_text") or "Thank you for shopping!",
        paper_size=branch_settings.get("paper_size") or "80mm",
        show_tax_pin=branch_settings.get("show_tax_pin", True),
        show_cashier_name=branch_settings.get("show_cashier_name", True),
    )


# ============================================================
# M-PESA STK PUSH
# ============================================================

@router.post("/orders/{order_id}/mpesa-stk-push")
def initiate_order_mpesa_stk_push(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("take_payment")),
    order_id: UUID,
    payload: dict,
):
    """Initiate an M-Pesa STK Push for an order's total amount."""
    from app.services.mpesa.config_helper import get_branch_mpesa_credentials

    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        ).with_for_update()
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status != OrderStatus.PENDING_PAYMENT:
        raise HTTPException(status_code=400, detail=f"Order is {order.status.value}, cannot initiate payment")

    # Check for existing PENDING attempt to prevent duplicate STK pushes
    existing_pending = db.execute(
        select(MpesaAttempt).where(
            MpesaAttempt.order_id == order.id,
            MpesaAttempt.status == "PENDING",
        )
    ).scalar_one_or_none()

    if existing_pending:
        raise HTTPException(status_code=409, detail="An M-Pesa payment request is already pending for this order.")

    # 1. Validate Input
    phone = payload.get("phone", "").strip()
    normalized_phone = normalize_phone(phone)

    total_amount = float(order.total)
    if total_amount < 1 or not total_amount.is_integer():
        raise HTTPException(status_code=400, detail="M-Pesa requires a whole-shilling order total of at least KES 1.")

    channel_type = str(payload.get("channel_type") or "TILL").upper()
    requested_account_number = (payload.get("account_number") or "").strip() or None

    if channel_type == "POCHI":
        raise HTTPException(
            status_code=400,
            detail="Pochi la Biashara does not support direct Daraja STK Push. Ask the customer to pay to your Pochi number and enter the 10-character M-Pesa code manually.",
        )

    # 2. Load Branch Credentials matched by channel type
    mpesa_creds = get_branch_mpesa_credentials(
        db,
        order.branch_id,
        channel_type=channel_type,
    )

    effective_till_number = mpesa_creds.get("till_number") if channel_type == "TILL" else None
    effective_account_number = (
        (requested_account_number or mpesa_creds.get("account_number"))
        if channel_type == "PAYBILL"
        else None
    )

    # 3. Call Daraja
    client = DarajaClient(
        consumer_key=mpesa_creds["consumer_key"],
        consumer_secret=mpesa_creds["consumer_secret"],
        shortcode=mpesa_creds["shortcode"],
        passkey=mpesa_creds["passkey"],
        environment=mpesa_creds["environment"],
    )

    try:
        result = client.stk_push(
            phone=normalized_phone,
            amount=total_amount,
            account_reference=order.order_code,
            transaction_desc=f"Order {order.order_code}",
            callback_url=mpesa_config.get_callback_url(),
            channel_type=channel_type,
            account_number=effective_account_number,
            till_number=effective_till_number,
        )
    except MpesaError as e:
        attempt = MpesaAttempt(
            organization_id=current_user.organization_id,
            branch_id=order.branch_id,
            order_id=order.id,
            phone=normalized_phone,
            amount=order.total,
            account_reference=order.order_code,
            channel_type=channel_type,
            channel_id=mpesa_creds.get("channel_id"),
            shortcode_used=mpesa_creds["shortcode"],
            account_number_used=effective_till_number if channel_type == "TILL" else effective_account_number,
            status="FAILED",
            result_desc=str(e),
            initiated_by_user_id=current_user.id,
            finalized_at=datetime.now(timezone.utc),
        )
        db.add(attempt)
        db.commit()
        raise HTTPException(status_code=400, detail=str(e))

    # 4. Save the PENDING Attempt
    attempt = MpesaAttempt(
        organization_id=current_user.organization_id,
        branch_id=order.branch_id,
        order_id=order.id,
        phone=normalized_phone,
        amount=order.total,
        account_reference=order.order_code,
        channel_type=channel_type,
        channel_id=mpesa_creds.get("channel_id"),
        shortcode_used=mpesa_creds["shortcode"],
        account_number_used=effective_till_number if channel_type == "TILL" else effective_account_number,
        merchant_request_id=result.get("merchant_request_id"),
        checkout_request_id=result.get("checkout_request_id"),
        status="PENDING",
        initiated_by_user_id=current_user.id,
        request_payload=result.get("raw"),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "success": True,
        "mpesa_attempt_id": str(attempt.id),
        "checkout_request_id": attempt.checkout_request_id,
        "message": result.get("customer_message") or "STK Push sent. Ask the customer to enter their M-Pesa PIN.",
    }
    

# ============================================================
# M-PESA STATUS POLL
# ============================================================

@router.get("/orders/{order_id}/mpesa-status")
def get_order_mpesa_status(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("view_mpesa_transactions")),
    order_id: UUID,
):
    """Poll the M-Pesa transaction status for an order."""
    from app.services.mpesa.config_helper import get_branch_mpesa_credentials

    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Find the transaction. We look at MpesaAttempt now instead of the old table.
    attempt = db.execute(
        select(MpesaAttempt)
        .where(MpesaAttempt.order_id == order.id)
        .order_by(MpesaAttempt.initiated_at.desc())
        .with_for_update()
    ).scalars().first()

    if not attempt:
        raise HTTPException(status_code=404, detail="No M-Pesa attempt found for this order")

    if attempt.status in ["SUCCESS", "FAILED", "CANCELLED", "RECONCILIATION_REQUIRED"]:
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": attempt.result_desc,
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
            "reconciliation_required": attempt.status == "RECONCILIATION_REQUIRED",
        }

    # If PENDING, fetch the exact channel credentials used in the attempt
    try:
        mpesa_creds = get_branch_mpesa_credentials(
            db,
            order.branch_id,
            attempt.channel_id,
            channel_type=attempt.channel_type,
        )
    except HTTPException:
        mpesa_creds = None

    if not (mpesa_creds and mpesa_creds["consumer_key"] and attempt.checkout_request_id):
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": attempt.result_desc or "Waiting for M-Pesa confirmation.",
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
        }

    try:
        if attempt.result_code is not None:
            status_data = {
                "result_code": attempt.result_code,
                "result_desc": attempt.result_desc,
                "receipt_number": attempt.mpesa_receipt,
            }
        else:
            client = DarajaClient(
                consumer_key=mpesa_creds["consumer_key"],
                consumer_secret=mpesa_creds["consumer_secret"],
                shortcode=mpesa_creds["shortcode"],
                passkey=mpesa_creds["passkey"],
                environment=mpesa_creds["environment"],
            )
            status_data = client.query_status(checkout_request_id=attempt.checkout_request_id)
    except Exception as exc:
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": str(exc),
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
        }

    result_code_value = status_data.get("result_code")
    if result_code_value is None:
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": status_data.get("result_desc") or "M-Pesa confirmation is still pending.",
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
        }

    result_code = str(result_code_value)
    result_desc = status_data.get("result_desc")

    if result_code not in {"0", "1032", "1037", "1", "2001", "2002"}:
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": str(result_desc or "Confirmation pending."),
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
        }

    attempt.result_code = result_code
    if result_desc is not None:
        attempt.result_desc = str(result_desc)

    if result_code in {"1032", "1037", "2001", "2002", "1"}:
        attempt.status = "CANCELLED" if result_code in {"1032", "1037", "2001"} else "FAILED"
        attempt.finalized_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(attempt)
        db.refresh(order)
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": attempt.result_desc,
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
        }

    receipt_number = status_data.get("receipt_number") or attempt.mpesa_receipt
    if receipt_number:
        receipt_number = str(receipt_number).strip()
        attempt.mpesa_receipt = receipt_number

    if (
        order.status != OrderStatus.PENDING_PAYMENT
        or not math.isclose(float(attempt.amount), float(order.total), rel_tol=0, abs_tol=0.01)
        or not receipt_number
    ):
        attempt.status = "RECONCILIATION_REQUIRED"
        attempt.result_desc = (
            f"{attempt.result_desc or ''} "
            "Safaricom confirmed payment, but the order state, amount, or receipt requires manual verification."
        ).strip()
        attempt.finalized_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(attempt)
        db.refresh(order)
        return {
            "mpesa_transaction_id": str(attempt.id),
            "status": attempt.status,
            "result_code": attempt.result_code,
            "result_desc": attempt.result_desc,
            "receipt_number": attempt.mpesa_receipt,
            "order_status": order.status.value,
            "reconciliation_required": True,
        }

    try:
        duplicate_receipt = db.execute(
            select(Payment)
            .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
            .where(
                Payment.organization_id == order.organization_id,
                Payment.payment_reference == receipt_number,
                PaymentAllocation.order_id != order.id,
            )
        ).scalar_one_or_none()

        if duplicate_receipt:
            attempt.status = "RECONCILIATION_REQUIRED"
            attempt.result_desc = "This M-Pesa receipt is already associated with another order."
            attempt.finalized_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(attempt)
            return {
                "mpesa_transaction_id": str(attempt.id),
                "status": attempt.status,
                "result_code": attempt.result_code,
                "result_desc": attempt.result_desc,
                "receipt_number": attempt.mpesa_receipt,
                "order_status": order.status.value,
                "reconciliation_required": True,
            }

        claimed = db.execute(
            sa_update(Order)
            .where(
                Order.id == order.id,
                Order.organization_id == order.organization_id,
                Order.status == OrderStatus.PENDING_PAYMENT,
            )
            .values(status=OrderStatus.PAID, payment_confirmed_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
        )

        if claimed.rowcount != 1:
            db.rollback()
            attempt = db.get(MpesaAttempt, attempt.id)
            if attempt:
                attempt.status = "RECONCILIATION_REQUIRED"
                attempt.result_code = "0"
                attempt.mpesa_receipt = receipt_number
                attempt.result_desc = "Concurrent modification — manual check needed."
                attempt.finalized_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(attempt)
            order = db.get(Order, order_id)
            return {
                "mpesa_transaction_id": str(attempt.id) if attempt else None,
                "status": "RECONCILIATION_REQUIRED",
                "result_code": "0",
                "result_desc": "Concurrent modification — manual check needed.",
                "receipt_number": receipt_number,
                "order_status": order.status.value if order else "UNKNOWN",
                "reconciliation_required": True,
            }

        db.refresh(order)

        StockService.record_sale(
            db=db,
            organization_id=order.organization_id,
            branch_id=order.branch_id,
            order=order,
            sale_items=order.items,
            actor_user_id=current_user.id,
        )
        _finalize_serialized_items(db, order.items)

        payment = Payment(
            organization_id=order.organization_id,
            branch_id=order.branch_id,
            method=PaymentMethod.MPESA,
            status=PaymentStatus.CONFIRMED,
            amount=order.total,
            change_given=Decimal("0"),
            payment_reference=receipt_number,
            payment_method_detail=attempt.channel_type,
            idempotency_key=f"mpesa-{receipt_number}",
            confirmed_at=datetime.now(timezone.utc),
            actor_user_id=current_user.id,
        )
        db.add(payment)
        db.flush()

        alloc = PaymentAllocation(
            organization_id=order.organization_id,
            payment_id=payment.id,
            order_id=order.id,
            amount_allocated=order.total,
        )
        db.add(alloc)

        attempt.status = "SUCCESS"
        attempt.result_desc = "M-Pesa payment confirmed and recorded successfully."
        attempt.payment_id = payment.id
        attempt.finalized_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(attempt)
        db.refresh(order)

    except HTTPException:
        db.rollback()
        attempt = db.get(MpesaAttempt, attempt.id)
        if attempt:
            attempt.status = "RECONCILIATION_REQUIRED"
            attempt.result_code = "0"
            attempt.mpesa_receipt = receipt_number
            attempt.result_desc = "Safaricom confirmed payment, but internal processing failed."
            attempt.finalized_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(attempt)

        return {
            "mpesa_transaction_id": str(attempt.id) if attempt else None,
            "status": "RECONCILIATION_REQUIRED",
            "result_code": "0",
            "result_desc": "Internal processing failed after payment.",
            "receipt_number": receipt_number,
            "order_status": "PENDING_PAYMENT",
            "reconciliation_required": True,
        }

    except Exception:
        db.rollback()
        attempt = db.get(MpesaAttempt, attempt.id)
        if attempt:
            attempt.status = "RECONCILIATION_REQUIRED"
            attempt.result_code = "0"
            attempt.mpesa_receipt = receipt_number
            attempt.result_desc = "Safaricom confirmed payment, but an unexpected error prevented confirmation."
            attempt.finalized_at = datetime.now(timezone.utc)
            db.commit()

        raise HTTPException(
            status_code=500,
            detail="Safaricom confirmed payment, but AJX TRADEPRO could not finish recording it.",
        )

    return {
        "mpesa_transaction_id": str(attempt.id),
        "status": attempt.status,
        "result_code": attempt.result_code,
        "result_desc": attempt.result_desc,
        "receipt_number": attempt.mpesa_receipt,
        "order_status": order.status.value,
        "reconciliation_required": False,
    }


@router.get("/orders")
def list_orders(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    limit: int = 100,
    skip: int = 0,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
):
    """List orders for the current branch with optional date filtering."""

    stmt = select(Order).where(
        Order.organization_id == current_user.organization_id
    )

    # Branch isolation
    if current_user.role != Role.OWNER or current_user.branch_id:
        stmt = stmt.where(Order.branch_id == current_user.branch_id)

    # Date filtering (PostgreSQL timezone-aware datetime)
    if from_date:
        try:
            start_date = datetime.strptime(
                from_date, "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail="Invalid from_date. Use YYYY-MM-DD format."
            )

        stmt = stmt.where(Order.created_at >= start_date)

    if to_date:
        try:
            end_date = datetime.strptime(
                to_date, "%Y-%m-%d"
            ).replace(tzinfo=timezone.utc) + timedelta(days=1)
        except ValueError:
            raise HTTPException(
                status_code=422,
                detail="Invalid to_date. Use YYYY-MM-DD format."
            )

        # Exclusive next-day boundary includes the entire selected day.
        stmt = stmt.where(Order.created_at < end_date)

    # Retrieve orders
    stmt = (
        stmt
        .order_by(Order.created_at.desc())
        .offset(skip)
        .limit(limit)
    )

    orders = db.execute(stmt).scalars().all()

    result = []

    for o in orders:
        cashier_name = "System"

        if o.cashier_id:
            cashier = db.get(User, o.cashier_id)
            if cashier:
                cashier_name = cashier.full_name

        customer_name = None

        if o.customer_id:
            customer = db.get(Customer, o.customer_id)
            if customer:
                customer_name = customer.name

        result.append({
            "id": str(o.id),
            "order_code": o.order_code,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "status": o.status.value,
            "total": str(o.total),
            "cashier_name": cashier_name,
            "customer_name": customer_name,
        })

    return result


@router.get("/scan/{barcode}")
def scan_barcode(
    *,
    barcode: str,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """Fast barcode lookup for barcode-mode POS."""
    from app.models.product_barcode import ProductBarcode

    bc = db.execute(
        select(ProductBarcode)
        .join(Product, Product.id == ProductBarcode.product_id)
        .where(
            ProductBarcode.organization_id == current_user.organization_id,
            ProductBarcode.barcode == barcode.strip(),
            Product.branch_id == current_user.branch_id,
            Product.is_active.is_(True),
        )
    ).scalar_one_or_none()

    if not bc:
        raise HTTPException(status_code=404, detail=f"Barcode {barcode} not found in this branch")

    product = db.get(Product, bc.product_id)
    default_tier = next(
        (t for t in product.price_tiers if t.is_default),
        product.price_tiers[0] if product.price_tiers else None,
    )

    return {
        "product_id": str(product.id),
        "name": product.name,
        "sku": product.sku,
        "barcode": bc.barcode,
        "base_unit": product.base_unit.value if hasattr(product.base_unit, "value") else str(product.base_unit),
        "stock": str(product.stock_quantity_base_units),
        "default_tier_id": str(default_tier.id) if default_tier else None,
        "default_tier_name": default_tier.tier_name if default_tier else None,
        "retail_price": str(default_tier.price) if default_tier else "0",
        "wholesale_price": str(default_tier.wholesale_price) if default_tier and default_tier.wholesale_price else None,
    }