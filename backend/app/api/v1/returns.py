from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import OrderStatus, RestockAction, ReturnStatus, Role, SerialStatus, MovementType
from app.models.order import Order, SaleItem
from app.models.returns import Return, ReturnItem
from app.models.serial_number import SerialNumber
from app.models.user import User
from app.models.wastage import WastageLog
from app.models.enums import WastageReason
from app.schemas.returns import ReturnCreate, ReturnResponse
from app.services.stock import StockService
from app.models.product import Product

router = APIRouter(prefix="/returns", tags=["returns"])


@router.post("", response_model=ReturnResponse, status_code=status.HTTP_201_CREATED)
def create_return(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: ReturnCreate,
) -> ReturnResponse:
    """
    Process a customer return.
    Automatically restocks items or writes them off based on the action.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Only managers can process returns")

    # 1. Validate the original order
    order = db.execute(
        select(Order).where(
            Order.id == payload.order_id,
            Order.organization_id == current_user.organization_id
        )
    ).scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in [OrderStatus.PAID, OrderStatus.PARTIALLY_PAID]:
        raise HTTPException(status_code=400, detail="Only paid orders can be returned")

    # 2. Generate return number
    count = db.query(Return).filter(Return.organization_id == current_user.organization_id).count()
    return_number = f"RET-{date.today().strftime('%Y%m%d')}-{count + 1:04d}"

    db_return = Return(
        organization_id=current_user.organization_id,
        branch_id=order.branch_id,
        order_id=order.id,
        customer_id=order.customer_id,
        return_number=return_number,
        reason=payload.reason,
        status=ReturnStatus.COMPLETED, # Instantly complete for now
        refund_method=payload.refund_method,
        processed_by_user_id=current_user.id,
    )
    db.add(db_return)
    db.flush()

    total_refund = Decimal("0")

    for item_in in payload.items:
        # 3. Validate the sale item
        sale_item = db.execute(
            select(SaleItem).where(
                SaleItem.id == item_in.sale_item_id,
                SaleItem.order_id == order.id
            )
        ).scalar_one_or_none()

        if not sale_item:
            raise HTTPException(status_code=404, detail=f"Sale item {item_in.sale_item_id} not found in this order")

        if item_in.quantity_returned > sale_item.quantity_sold:
            raise HTTPException(
                status_code=400, 
                detail=f"Cannot return {item_in.quantity_returned}, only {sale_item.quantity_sold} were sold"
            )

        # Calculate refund amount based on unit price
        refund_amount = item_in.quantity_returned * sale_item.unit_price
        total_refund += refund_amount

        db_item = ReturnItem(
            organization_id=current_user.organization_id,
            return_id=db_return.id,
            sale_item_id=sale_item.id,
            quantity_returned=item_in.quantity_returned,
            refund_amount=refund_amount,
            restock_action=item_in.restock_action,
            serial_number_id=sale_item.serial_number_id,
        )
        db.add(db_item)

        # 4. Handle the stock impact
        base_qty_returned = item_in.quantity_returned * (sale_item.base_unit_quantity / sale_item.quantity_sold)
        
        if item_in.restock_action == RestockAction.RESTOCK:
            # Add back to stock
            StockService._record_movement(
                db=db, organization_id=current_user.organization_id, branch_id=order.branch_id,
                product=db.get(Product, sale_item.product_id), 
                movement_type=MovementType.RETURN_IN,
                qty_change=base_qty_returned, 
                cost_per_base_unit=sale_item.cost_per_base_unit_snapshot,
                reference_type="Return", reference_id=db_return.id,
                serial_number_id=sale_item.serial_number_id,
                actor_user_id=current_user.id
            )
            # If serialized, put it back to IN_STOCK
            if sale_item.serial_number_id:
                serial = db.get(SerialNumber, sale_item.serial_number_id)
                if serial:
                    serial.status = SerialStatus.IN_STOCK
                    serial.sale_item_id = None

        elif item_in.restock_action == RestockAction.WRITE_OFF:
            # Create a wastage log instead of restocking
            loss_amount = base_qty_returned * sale_item.cost_per_base_unit_snapshot
            wastage = WastageLog(
                organization_id=current_user.organization_id,
                branch_id=order.branch_id,
                product_id=sale_item.product_id,
                serial_number_id=sale_item.serial_number_id,
                base_unit_quantity=base_qty_returned,
                cost_per_base_unit_snapshot=sale_item.cost_per_base_unit_snapshot,
                financial_loss=loss_amount,
                reason_category=WastageReason.DAMAGED,
                reason_note=f"Returned from order {order.order_code} - written off",
                actor_user_id=current_user.id,
                approval_status="APPROVED", # Manager is processing this, auto-approve
                approved_by_user_id=current_user.id,
            )
            db.add(wastage)
            
            if sale_item.serial_number_id:
                serial = db.get(SerialNumber, sale_item.serial_number_id)
                if serial:
                    serial.status = SerialStatus.WRITTEN_OFF

    db_return.refund_amount = total_refund
    db.commit()
    db.refresh(db_return)
    return db_return