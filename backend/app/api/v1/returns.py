
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api import deps
from app.core.permissions import require_permission
from app.models.audit_log import AuditAction
from app.models.enums import (
    MovementType,
    OrderStatus,
    RestockAction,
    ReturnStatus,
    SerialStatus,
    WastageReason,
)
from app.models.order import Order, SaleItem
from app.models.product import Product
from app.models.returns import Return, ReturnItem
from app.models.serial_number import SerialNumber
from app.models.user import User
from app.models.wastage import WastageLog
from app.schemas.returns import ReturnCreate, ReturnResponse
from app.services.audit import log_audit
from app.services.stock import StockService

router = APIRouter(prefix="/returns", tags=["returns"])


@router.post(
    "",
    response_model=ReturnResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_return(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(require_permission("refund_payment")),
    payload: ReturnCreate,
) -> ReturnResponse:
    """
    Process a customer return.

    Validates cumulative returned quantities, records the refund destination,
    and applies the requested inventory action.
    """

    organization_id = current_user.organization_id

    # ---------------------------------------------------------
    # 1. Lock and validate the original order.
    #
    # Locking the order helps serialize return requests for the
    # same order, preventing concurrent duplicate refunds.
    # ---------------------------------------------------------
    order = db.execute(
        select(Order)
        .where(
            Order.id == payload.order_id,
            Order.organization_id == organization_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    if order.status not in (
        OrderStatus.PAID,
        OrderStatus.PARTIALLY_PAID,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only paid orders can be returned",
        )

    if not payload.items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one return item is required",
        )

    # ---------------------------------------------------------
    # 2. Normalize refund destination detail.
    # ---------------------------------------------------------
    refund_method_detail = (
        payload.refund_method_detail.strip()
        if payload.refund_method_detail
        else None
    )

    if refund_method_detail == "":
        refund_method_detail = None

    # ---------------------------------------------------------
    # 3. Aggregate requested quantities.
    #
    # This catches duplicate sale_item_id entries in the same
    # request before any stock movements are recorded.
    # ---------------------------------------------------------
    requested_quantities: dict[UUID, Decimal] = {}

    for item_in in payload.items:
        requested_quantities[item_in.sale_item_id] = (
            requested_quantities.get(
                item_in.sale_item_id,
                Decimal("0"),
            )
            + item_in.quantity_returned
        )

    requested_sale_item_ids = list(requested_quantities.keys())

    # ---------------------------------------------------------
    # 4. Load and lock all requested sale items.
    # ---------------------------------------------------------
    sale_items_result = db.execute(
        select(SaleItem)
        .where(
            SaleItem.order_id == order.id,
            SaleItem.id.in_(requested_sale_item_ids),
        )
        .with_for_update()
    )

    sale_items = {
        sale_item.id: sale_item
        for sale_item in sale_items_result.scalars().all()
    }

    for sale_item_id in requested_sale_item_ids:
        if sale_item_id not in sale_items:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Sale item {sale_item_id} "
                    "not found in this order"
                ),
            )

    # ---------------------------------------------------------
    # 5. Calculate previously returned quantities.
    #
    # APPROVED and COMPLETED returns are included because these
    # are the statuses used by the financial reporting logic.
    # ---------------------------------------------------------
    previous_returns_result = db.execute(
        select(
            ReturnItem.sale_item_id,
            func.coalesce(
                func.sum(ReturnItem.quantity_returned),
                Decimal("0"),
            ),
        )
        .join(
            Return,
            Return.id == ReturnItem.return_id,
        )
        .where(
            Return.organization_id == organization_id,
            Return.order_id == order.id,
            Return.status.in_(
                (
                    ReturnStatus.APPROVED,
                    ReturnStatus.COMPLETED,
                )
            ),
            ReturnItem.sale_item_id.in_(requested_sale_item_ids),
        )
        .group_by(ReturnItem.sale_item_id)
    )

    previously_returned = {
        sale_item_id: Decimal(str(quantity or 0))
        for sale_item_id, quantity in previous_returns_result.all()
    }

    # ---------------------------------------------------------
    # 6. Validate cumulative return quantities.
    # ---------------------------------------------------------
    for sale_item_id, requested_quantity in requested_quantities.items():
        sale_item = sale_items[sale_item_id]

        sold_quantity = Decimal(str(sale_item.quantity_sold or 0))
        already_returned = previously_returned.get(
            sale_item_id,
            Decimal("0"),
        )

        remaining_quantity = sold_quantity - already_returned

        if requested_quantity > remaining_quantity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot return {requested_quantity} units of "
                    f"sale item {sale_item_id}. "
                    f"Sold: {sold_quantity}, "
                    f"already returned: {already_returned}, "
                    f"remaining returnable: {max(remaining_quantity, Decimal('0'))}."
                ),
            )

    # ---------------------------------------------------------
    # 7. Generate return number.
    # ---------------------------------------------------------
    count = (
        db.query(Return)
        .filter(
            Return.organization_id == organization_id,
        )
        .count()
    )

    return_number = (
        f"RET-{date.today().strftime('%Y%m%d')}-{count + 1:04d}"
    )

    # ---------------------------------------------------------
    # 8. Create the return record.
    # ---------------------------------------------------------
    db_return = Return(
        organization_id=organization_id,
        branch_id=order.branch_id,
        order_id=order.id,
        customer_id=order.customer_id,
        return_number=return_number,
        reason=payload.reason,
        status=ReturnStatus.COMPLETED,
        refund_method=payload.refund_method,
        refund_method_detail=refund_method_detail,
        processed_by_user_id=current_user.id,
    )

    db.add(db_return)
    db.flush()

    total_refund = Decimal("0")

    # ---------------------------------------------------------
    # 9. Process each return item.
    # ---------------------------------------------------------
    for item_in in payload.items:
        sale_item = sale_items[item_in.sale_item_id]

        sold_quantity = Decimal(str(sale_item.quantity_sold or 0))

        if sold_quantity <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot return an item with an invalid sold quantity",
            )

        base_unit_quantity = Decimal(
            str(sale_item.base_unit_quantity or 0)
        )

        cost_per_base_unit = Decimal(
            str(sale_item.cost_per_base_unit_snapshot or 0)
        )

        unit_price = Decimal(str(sale_item.unit_price or 0))

        refund_amount = (
            item_in.quantity_returned * unit_price
        )

        total_refund += refund_amount

        db_item = ReturnItem(
            organization_id=organization_id,
            return_id=db_return.id,
            sale_item_id=sale_item.id,
            quantity_returned=item_in.quantity_returned,
            refund_amount=refund_amount,
            restock_action=item_in.restock_action,
            serial_number_id=sale_item.serial_number_id,
        )

        db.add(db_item)

        # Convert returned selling units into base inventory units.
        base_qty_returned = (
            item_in.quantity_returned
            * (base_unit_quantity / sold_quantity)
        )

        # -----------------------------------------------------
        # RESTOCK
        # -----------------------------------------------------
        if item_in.restock_action == RestockAction.RESTOCK:
            product = db.get(Product, sale_item.product_id)

            if not product:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=(
                        f"Product {sale_item.product_id} "
                        "for this sale item was not found"
                    ),
                )

            StockService._record_movement(
                db=db,
                organization_id=organization_id,
                branch_id=order.branch_id,
                product=product,
                movement_type=MovementType.RETURN_IN,
                qty_change=base_qty_returned,
                cost_per_base_unit=cost_per_base_unit,
                reference_type="Return",
                reference_id=db_return.id,
                serial_number_id=sale_item.serial_number_id,
                actor_user_id=current_user.id,
            )

            if sale_item.serial_number_id:
                serial = db.get(
                    SerialNumber,
                    sale_item.serial_number_id,
                )

                if serial:
                    serial.status = SerialStatus.IN_STOCK
                    serial.sale_item_id = None

        # -----------------------------------------------------
        # WRITE OFF
        # -----------------------------------------------------
        elif item_in.restock_action == RestockAction.WRITE_OFF:
            loss_amount = (
                base_qty_returned * cost_per_base_unit
            )

            wastage = WastageLog(
                organization_id=organization_id,
                branch_id=order.branch_id,
                product_id=sale_item.product_id,
                serial_number_id=sale_item.serial_number_id,
                base_unit_quantity=base_qty_returned,
                cost_per_base_unit_snapshot=cost_per_base_unit,
                financial_loss=loss_amount,
                reason_category=WastageReason.DAMAGED,
                reason_note=(
                    f"Returned from order {order.order_code} - written off"
                ),
                actor_user_id=current_user.id,
                approval_status="APPROVED",
                approved_by_user_id=current_user.id,
            )

            db.add(wastage)

            if sale_item.serial_number_id:
                serial = db.get(
                    SerialNumber,
                    sale_item.serial_number_id,
                )

                if serial:
                    serial.status = SerialStatus.WRITTEN_OFF

    # ---------------------------------------------------------
    # 10. Save final refund amount.
    # ---------------------------------------------------------
    db_return.refund_amount = total_refund

    # ---------------------------------------------------------
    # 11. Audit log.
    # ---------------------------------------------------------
    refund_destination = str(payload.refund_method)

    if refund_method_detail:
        refund_destination += f" ({refund_method_detail})"

    log_audit(
        db,
        action=AuditAction.REFUND,
        organization_id=organization_id,
        actor_user_id=current_user.id,
        entity_type="Return",
        entity_id=str(db_return.id),
        description=(
            f"Return {db_return.return_number} processed — "
            f"KES {total_refund} refund via {refund_destination}"
        ),
    )

    # ---------------------------------------------------------
    # 12. Commit and return.
    # ---------------------------------------------------------
    db.commit()
    db.refresh(db_return)

    return db_return
