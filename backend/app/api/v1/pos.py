from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.api import deps
from app.core.config import settings as app_settings
from app.models.branch import Branch
from app.models.customer import Customer
from app.models.enums import (
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    Role,
    SerialStatus,
)
from app.models.mpesa_transaction import MpesaTransaction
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
    PaymentRequest,
    PaymentResponse,
    ReceiptLine,
    ReceiptResponse,
)
from app.services.costing import CostingService
from app.services.mpesa_client import initiate_stk_push, normalize_phone, query_stk_status
from app.services.order_number import OrderNumberService
from app.services.stock import StockService

router = APIRouter(prefix="/pos", tags=["pos"])


def _get_org_mpesa_settings(db: Session, org_id) -> dict:
    """Extract M-Pesa settings from organization.settings JSONB."""
    org = db.get(Organization, org_id)
    if not org:
        return {}
    return dict(org.settings or {})


@router.post("/checkout", response_model=CheckoutResponse)
def checkout(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: CheckoutRequest,
) -> CheckoutResponse:
    """
    Convert a cart payload into an Order in PENDING_PAYMENT state.
    Validates stock, calculates tax and profit, generates order code.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    if not current_user.branch_id:
        raise HTTPException(status_code=400, detail="User must be assigned to a branch")

    if not hasattr(payload, "items") or not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    order_code = OrderNumberService.next_order_code(db, current_user.organization_id)

    order = Order(
        organization_id=current_user.organization_id,
        branch_id=current_user.branch_id,
        customer_id=payload.customer_id,
        cashier_id=current_user.id,
        cart_session_id=payload.cart_session_id,
        order_code=order_code,
        status=OrderStatus.PENDING_PAYMENT,
        cost_method_used="WEIGHTED_AVERAGE",
        subtotal=Decimal("0"),
        discount_total=payload.discount_total,
        tax_total=Decimal("0"),
        total=Decimal("0"),
        total_cogs=Decimal("0"),
        gross_profit=Decimal("0"),
    )
    db.add(order)
    db.flush()

    subtotal = Decimal("0")
    total_tax = Decimal("0")
    total_cogs = Decimal("0")

    for line in payload.items:
        product = None
        if line.get("product_id"):
            product = db.get(Product, line["product_id"])
        elif line.get("barcode"):
            bc = db.execute(
                select(ProductBarcode).where(
                    ProductBarcode.organization_id == current_user.organization_id,
                    ProductBarcode.barcode == line["barcode"],
                )
            ).scalar_one_or_none()
            if bc:
                product = db.get(Product, bc.product_id)

        if not product or product.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail=f"Product not found for line {line}")

        tier = db.get(ProductPriceTier, line["tier_id"])
        if not tier or tier.product_id != product.id:
            raise HTTPException(status_code=400, detail=f"Invalid tier for product {product.name}")

        base_qty = Decimal(str(line["quantity"])) * tier.base_unit_quantity
        if base_qty > product.stock_quantity_base_units:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {product.name}. Requested: {base_qty}, available: {product.stock_quantity_base_units}",
            )

        cost_snapshot = CostingService.snapshot_for_sale(db, product.id)
        line_cogs = base_qty * cost_snapshot
        line_total = Decimal(str(line["quantity"])) * tier.price
        line_profit = line_total - line_cogs

        line_tax = line_total * product.tax_rate

        serial_id = None
        serial_obj = None
        if product.is_serialized:
            sn = line.get("serial_number")
            if not sn:
                raise HTTPException(status_code=400, detail=f"Serial number required for {product.name}")
            serial_obj = db.execute(
                select(SerialNumber).where(
                    SerialNumber.organization_id == current_user.organization_id,
                    SerialNumber.serial_number == sn,
                )
            ).scalar_one_or_none()
            if not serial_obj:
                raise HTTPException(status_code=404, detail=f"Serial {sn} not found")
            if serial_obj.status != SerialStatus.IN_STOCK:
                raise HTTPException(status_code=400, detail=f"Serial {sn} not available (status: {serial_obj.status.value})")
            serial_id = serial_obj.id

        today = datetime.utcnow().date()
        warranty_end = None
        if product.warranty_period_days > 0:
            warranty_end = today + timedelta(days=product.warranty_period_days)

        sale_item = SaleItem(
            organization_id=current_user.organization_id,
            order_id=order.id,
            product_id=product.id,
            tier_id=tier.id,
            tier_name_snapshot=tier.tier_name,
            base_unit_quantity=base_qty,
            quantity_sold=Decimal(str(line["quantity"])),
            unit_price=tier.price,
            line_total=line_total,
            cost_per_base_unit_snapshot=cost_snapshot,
            line_cogs=line_cogs,
            line_profit=line_profit,
            discount_amount=Decimal("0"),
            tax_amount=line_tax,
            serial_number_id=serial_id,
            warranty_start_date=today if warranty_end else None,
            warranty_end_date=warranty_end,
            warranty_terms=f"{product.warranty_period_days} days manufacturer warranty",
        )
        db.add(sale_item)
        db.flush()

        if serial_obj:
            serial_obj.sale_item_id = sale_item.id
            serial_obj.status = SerialStatus.SOLD
            serial_obj.warranty_start_date = today if warranty_end else None
            serial_obj.warranty_end_date = warranty_end

        subtotal += line_total
        total_tax += line_tax
        total_cogs += line_cogs

    order.subtotal = subtotal
    order.tax_total = total_tax
    order.total = subtotal - order.discount_total + total_tax
    order.total_cogs = total_cogs
    order.gross_profit = subtotal - total_cogs

    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/pay", response_model=PaymentResponse)
def pay_order(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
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
        )
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    existing = db.execute(
        select(Payment).where(
            Payment.organization_id == current_user.organization_id,
            Payment.idempotency_key == payload.idempotency_key,
        )
    ).scalar_one_or_none()
    if existing:
        return PaymentResponse(
            payment_id=existing.id,
            status=existing.status.value,
            amount=existing.amount,
            change_given=existing.change_given,
            payment_reference=existing.payment_reference,
        )

    if order.status != OrderStatus.PENDING_PAYMENT:
        raise HTTPException(status_code=400, detail=f"Order is {order.status.value}, cannot pay")

    change = Decimal("0")
    customer = None

    if payload.method == PaymentMethod.ON_ACCOUNT:
        if not order.customer_id:
            raise HTTPException(
                status_code=400,
                detail="Credit sales require a customer. Please select a customer first.",
            )

        customer = db.get(Customer, order.customer_id)
        if not customer or customer.organization_id != current_user.organization_id:
            raise HTTPException(status_code=404, detail="Customer not found")

        if not customer.is_active:
            raise HTTPException(status_code=400, detail="Customer account is inactive")

        new_balance = customer.store_credit_balance + order.total
        if new_balance > customer.credit_limit:
            available = customer.credit_limit - customer.store_credit_balance
            raise HTTPException(
                status_code=400,
                detail=f"Credit limit exceeded. Available: KES {available:.2f}, Requested: KES {order.total:.2f}",
            )

        payload.amount = order.total

    elif payload.method == PaymentMethod.CASH:
        if payload.amount < order.total:
            raise HTTPException(status_code=400, detail=f"Cash amount {payload.amount} is less than total {order.total}")
        change = payload.amount - order.total

    payment = Payment(
        organization_id=current_user.organization_id,
        branch_id=order.branch_id,
        method=payload.method,
        status=PaymentStatus.CONFIRMED if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT] else PaymentStatus.INITIATED,
        amount=payload.amount,
        change_given=change,
        payment_reference=payload.payment_reference,
        idempotency_key=payload.idempotency_key,
        actor_user_id=current_user.id,
        confirmed_at=datetime.now(timezone.utc) if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT] else None,
    )
    db.add(payment)
    db.flush()

    alloc = PaymentAllocation(
        organization_id=current_user.organization_id,
        payment_id=payment.id,
        order_id=order.id,
        amount_allocated=min(payload.amount, order.total),
    )
    db.add(alloc)

    if payload.method in [PaymentMethod.CASH, PaymentMethod.ON_ACCOUNT]:
        StockService.record_sale(
            db=db,
            organization_id=current_user.organization_id,
            branch_id=order.branch_id,
            order=order,
            sale_items=order.items if hasattr(order, "items") else order.sale_items,
            actor_user_id=current_user.id,
        )
        order.status = OrderStatus.PAID
        order.payment_confirmed_at = datetime.now(timezone.utc)

        if payload.method == PaymentMethod.ON_ACCOUNT and customer:
            customer.store_credit_balance = customer.store_credit_balance + order.total

    db.commit()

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
    org_settings = dict(org.settings or {}) if org else {}

    # Build receipt lines (round quantity to the product's precision)
    lines = []
    for item in order.items:
        product = db.get(Product, item.product_id)
        serial = db.get(SerialNumber, item.serial_number_id) if item.serial_number_id else None
        
        # Round to sensible precision based on base unit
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
                line_total=item.line_total,
                serial_number=serial.serial_number if serial else None,
                warranty_until=item.warranty_end_date,
            )
        )

    # Get the payment(s) — may be split
    payments = db.execute(
        select(Payment)
        .join(PaymentAllocation, PaymentAllocation.payment_id == Payment.id)
        .where(
            PaymentAllocation.order_id == order.id,
            Payment.status == PaymentStatus.CONFIRMED,
        )
    ).scalars().all()

    # Aggregate payment info
    total_paid = sum((p.amount for p in payments), Decimal("0"))
    total_change = sum((p.change_given for p in payments), Decimal("0"))
    
    # Payment method summary (e.g. "CASH + MPESA" if split)
    if len(payments) == 1:
        payment_method = payments[0].method.value
        payment_reference = payments[0].payment_reference
    elif len(payments) > 1:
        payment_method = " + ".join(sorted(set(p.method.value for p in payments)))
        # Show all references joined
        refs = [p.payment_reference for p in payments if p.payment_reference]
        payment_reference = ", ".join(refs) if refs else None
    else:
        payment_method = "UNKNOWN"
        payment_reference = None

    return ReceiptResponse(
        organization_name=org.name if org else "AJX TRADEPRO",
        organization_phone=org_settings.get("phone"),
        organization_address=org_settings.get("address"),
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
        change=total_change,
        payment_method=payment_method,
        payment_reference=payment_reference,
    )

# ============================================================
# M-PESA STK PUSH
# ============================================================

@router.post("/orders/{order_id}/mpesa-stk-push")
def initiate_order_mpesa_stk_push(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
    payload: dict,
):
    """Initiate an M-Pesa STK Push for an order's total amount."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status != OrderStatus.PENDING_PAYMENT:
        raise HTTPException(status_code=400, detail=f"Order is {order.status.value}, cannot initiate payment")

    existing_pending = db.execute(
        select(MpesaTransaction).where(
            MpesaTransaction.order_id == order.id,
            MpesaTransaction.status == "PENDING",
        )
    ).scalar_one_or_none()

    if existing_pending:
        raise HTTPException(status_code=409, detail="An M-Pesa payment request is already pending for this order.")

    mpesa = _get_org_mpesa_settings(db, current_user.organization_id)

    if not mpesa.get("mpesa_enabled"):
        raise HTTPException(status_code=400, detail="M-Pesa is not enabled for this organization.")

    if not all(
        [
            mpesa.get("mpesa_consumer_key"),
            mpesa.get("mpesa_consumer_secret"),
            mpesa.get("mpesa_shortcode"),
            mpesa.get("mpesa_passkey"),
        ]
    ):
        raise HTTPException(status_code=400, detail="M-Pesa credentials are incomplete.")

    phone = payload.get("phone", "").strip()
    normalized_phone = normalize_phone(phone)
    total_amount = float(order.total)

    if total_amount < 1 or not total_amount.is_integer():
        raise HTTPException(status_code=400, detail="M-Pesa requires a whole-shilling order total of at least KES 1.")

    callback_url = (app_settings.MPESA_CALLBACK_URL or "").strip()
    parts = urlsplit(callback_url)
    if parts.scheme != "https" or not parts.netloc or parts.hostname == "example.com":
        raise HTTPException(
            status_code=503,
            detail="A public HTTPS M-Pesa callback URL must be configured before STK Push can be used.",
        )

    try:
        result = initiate_stk_push(
            consumer_key=mpesa["mpesa_consumer_key"],
            consumer_secret=mpesa["mpesa_consumer_secret"],
            shortcode=mpesa["mpesa_shortcode"],
            passkey=mpesa["mpesa_passkey"],
            phone=normalized_phone,
            amount=total_amount,
            account_reference=order.order_code,
            transaction_desc=f"Order {order.order_code}",
            callback_url=callback_url,
            env=mpesa.get("mpesa_env") or "sandbox",
            method=mpesa.get("mpesa_method") or "TILL",
            account_number=mpesa.get("mpesa_account_number"),
        )
    except HTTPException:
        raise

    transaction = MpesaTransaction(
        organization_id=current_user.organization_id,
        branch_id=order.branch_id,
        order_id=order.id,
        phone=normalized_phone,
        amount=order.total,
        account_reference=order.order_code,
        transaction_desc=f"Order {order.order_code}",
        merchant_request_id=result.get("merchant_request_id"),
        checkout_request_id=result.get("checkout_request_id"),
        status="PENDING",
        initiated_by_user_id=current_user.id,
    )
    db.add(transaction)
    db.commit()
    db.refresh(transaction)

    return {
        "success": True,
        "mpesa_transaction_id": str(transaction.id),
        "checkout_request_id": transaction.checkout_request_id,
        "message": "STK Push sent. Ask the customer to enter their M-Pesa PIN.",
    }


# ============================================================
# M-PESA STATUS POLL
# ============================================================

@router.get("/orders/{order_id}/mpesa-status")
def get_order_mpesa_status(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    order_id: UUID,
):
    """Poll the M-Pesa transaction status for an order."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER, Role.ACCOUNTANT]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    order = db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    transaction = db.execute(
        select(MpesaTransaction)
        .where(MpesaTransaction.order_id == order.id)
        .order_by(MpesaTransaction.created_at.desc())
    ).scalars().first()

    if not transaction:
        raise HTTPException(status_code=404, detail="No M-Pesa transaction for this order")

    if transaction.status != "PENDING":
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": transaction.result_desc,
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
            "reconciliation_required": transaction.status == "RECONCILIATION_REQUIRED",
        }

    mpesa = _get_org_mpesa_settings(db, current_user.organization_id)

    if not (
        mpesa.get("mpesa_consumer_key")
        and mpesa.get("mpesa_consumer_secret")
        and transaction.checkout_request_id
    ):
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": transaction.result_desc or "Waiting for M-Pesa confirmation.",
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
        }

    try:
        if transaction.result_code is not None:
            status_data = {
                "result_code": transaction.result_code,
                "result_desc": transaction.result_desc,
                "receipt_number": transaction.mpesa_receipt_number,
            }
        else:
            status_data = query_stk_status(
                consumer_key=mpesa["mpesa_consumer_key"],
                consumer_secret=mpesa["mpesa_consumer_secret"],
                shortcode=mpesa["mpesa_shortcode"],
                passkey=mpesa["mpesa_passkey"],
                checkout_request_id=transaction.checkout_request_id,
                env=mpesa.get("mpesa_env") or "sandbox",
            )
    except HTTPException as exc:
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": str(exc.detail),
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
        }

    result_code_value = status_data.get("result_code")
    if result_code_value is None:
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": status_data.get("result_desc") or "M-Pesa confirmation is still pending.",
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
        }

    result_code = str(result_code_value)
    result_desc = status_data.get("result_desc")

    if result_code not in {"0", "1032", "1037", "1", "2001"}:
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": str(result_desc or "Confirmation pending."),
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
        }

    transaction.result_code = result_code
    if result_desc is not None:
        transaction.result_desc = str(result_desc)

    if result_code in {"1032", "1037", "2001", "1"}:
        transaction.status = "CANCELLED" if result_code in {"1032", "1037", "2001"} else "FAILED"
        db.commit()
        db.refresh(transaction)
        db.refresh(order)
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": transaction.result_desc,
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
        }

    receipt_number = status_data.get("receipt_number") or transaction.mpesa_receipt_number
    if receipt_number:
        receipt_number = str(receipt_number).strip()
        transaction.mpesa_receipt_number = receipt_number

    if (
        order.status != OrderStatus.PENDING_PAYMENT
        or not math.isclose(float(transaction.amount), float(order.total), rel_tol=0, abs_tol=0.01)
        or not receipt_number
    ):
        transaction.status = "RECONCILIATION_REQUIRED"
        transaction.result_desc = (
            f"{transaction.result_desc or ''} "
            "Safaricom confirmed payment, but the order state, amount, or receipt requires manual verification."
        ).strip()
        db.commit()
        db.refresh(transaction)
        db.refresh(order)
        return {
            "mpesa_transaction_id": str(transaction.id),
            "status": transaction.status,
            "result_code": transaction.result_code,
            "result_desc": transaction.result_desc,
            "receipt_number": transaction.mpesa_receipt_number,
            "order_status": order.status.value,
            "reconciliation_required": True,
        }

    try:
        duplicate_receipt = db.execute(
            select(Payment).where(
                Payment.organization_id == order.organization_id,
                Payment.payment_reference == receipt_number,
                Payment.order_id != order.id,
            )
        ).scalar_one_or_none()

        if duplicate_receipt:
            transaction.status = "RECONCILIATION_REQUIRED"
            transaction.result_desc = "This M-Pesa receipt is already associated with another order."
            db.commit()
            db.refresh(transaction)
            return {
                "mpesa_transaction_id": str(transaction.id),
                "status": transaction.status,
                "result_code": transaction.result_code,
                "result_desc": transaction.result_desc,
                "receipt_number": transaction.mpesa_receipt_number,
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
            transaction = db.get(MpesaTransaction, transaction.id)
            if transaction:
                transaction.status = "RECONCILIATION_REQUIRED"
                transaction.result_code = "0"
                transaction.mpesa_receipt_number = receipt_number
                transaction.result_desc = "Concurrent modification — manual check needed."
                db.commit()
                db.refresh(transaction)
            order = db.get(Order, order_id)
            return {
                "mpesa_transaction_id": str(transaction.id) if transaction else None,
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

        payment = Payment(
            organization_id=order.organization_id,
            branch_id=order.branch_id,
            method=PaymentMethod.MPESA,
            status=PaymentStatus.CONFIRMED,
            amount=order.total,
            change_given=Decimal("0"),
            payment_reference=receipt_number,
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

        transaction.status = "SUCCESS"
        transaction.result_desc = "M-Pesa payment confirmed and recorded successfully."
        db.commit()
        db.refresh(transaction)
        db.refresh(order)

    except HTTPException:
        db.rollback()
        transaction = db.get(MpesaTransaction, transaction.id)
        if transaction:
            transaction.status = "RECONCILIATION_REQUIRED"
            transaction.result_code = "0"
            transaction.mpesa_receipt_number = receipt_number
            transaction.result_desc = "Safaricom confirmed payment, but internal processing failed."
            db.commit()
            db.refresh(transaction)

        return {
            "mpesa_transaction_id": str(transaction.id) if transaction else None,
            "status": "RECONCILIATION_REQUIRED",
            "result_code": "0",
            "result_desc": "Internal processing failed after payment.",
            "receipt_number": receipt_number,
            "order_status": "PENDING_PAYMENT",
            "reconciliation_required": True,
        }

    except Exception:
        db.rollback()
        transaction = db.get(MpesaTransaction, transaction.id)
        if transaction:
            transaction.status = "RECONCILIATION_REQUIRED"
            transaction.result_code = "0"
            transaction.mpesa_receipt_number = receipt_number
            transaction.result_desc = "Safaricom confirmed payment, but an unexpected error prevented confirmation."
            db.commit()

        raise HTTPException(
            status_code=500,
            detail="Safaricom confirmed payment, but AJX TRADEPRO could not finish recording it.",
        )

    return {
        "mpesa_transaction_id": str(transaction.id),
        "status": transaction.status,
        "result_code": transaction.result_code,
        "result_desc": transaction.result_desc,
        "receipt_number": transaction.mpesa_receipt_number,
        "order_status": order.status.value,
        "reconciliation_required": False,
    }