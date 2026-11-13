from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.branch import Branch
from app.models.customer import Customer
from app.models.enums import MovementType, RepairStatus, Role
from app.models.product import Product
from app.models.repair import Repair, RepairPart
from app.models.serial_number import SerialNumber
from app.models.user import User
from app.schemas.repair import (
    RepairCreate,
    RepairDeliverRequest,
    RepairPartAdd,
    RepairResponse,
    RepairUpdate,
)
from app.services.costing import CostingService
from app.services.stock import StockService

router = APIRouter(prefix="/repairs", tags=["repairs"])


@router.post("", response_model=RepairResponse, status_code=status.HTTP_201_CREATED)
def create_repair(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: RepairCreate,
) -> RepairResponse:
    """Create a new repair intake."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER, Role.WAREHOUSE]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    # Validate branch
    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    # Validate product
    product = db.get(Product, payload.product_id)
    if not product or product.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Product not found")

    # Auto-detect warranty based on serial
    is_under_warranty = False
    if payload.serial_number_id:
        serial = db.get(SerialNumber, payload.serial_number_id)
        if serial and serial.warranty_end_date:
            end_date = serial.warranty_end_date
            if hasattr(end_date, "date"):
                end_date = end_date.date()
            is_under_warranty = end_date >= date.today()

    count = db.query(Repair).filter(
        Repair.organization_id == current_user.organization_id
    ).count()
    repair_number = f"REP-{date.today().strftime('%Y%m%d')}-{count + 1:04d}"

    repair = Repair(
        organization_id=current_user.organization_id,
        branch_id=payload.branch_id,
        repair_number=repair_number,
        customer_id=payload.customer_id,
        product_id=payload.product_id,
        serial_number_id=payload.serial_number_id,
        reported_issue=payload.reported_issue,
        status=RepairStatus.RECEIVED,
        is_under_warranty=is_under_warranty,
        promised_at=payload.promised_at,
        notes=payload.notes,
        labor_cost=Decimal("0"),
        parts_cost=Decimal("0"),
        total_cost=Decimal("0"),
        amount_paid=Decimal("0"),
    )
    db.add(repair)

    # Mark serial as IN_REPAIR if provided
    if payload.serial_number_id:
        serial = db.get(SerialNumber, payload.serial_number_id)
        if serial:
            serial.status = "IN_REPAIR"

    db.commit()
    db.refresh(repair)
    return repair


@router.patch("/{repair_id}", response_model=RepairResponse)
def update_repair(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    repair_id: UUID,
    payload: RepairUpdate,
) -> RepairResponse:
    """Update status, diagnosis, or labor cost."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.WAREHOUSE]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    repair = db.execute(
        select(Repair).where(
            Repair.id == repair_id,
            Repair.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not repair:
        raise HTTPException(status_code=404, detail="Repair not found")

    if payload.status is not None:
        repair.status = payload.status
        if payload.status == RepairStatus.READY:
            repair.completed_at = datetime.now(timezone.utc)

    if payload.diagnosis is not None:
        repair.diagnosis = payload.diagnosis
    if payload.assigned_to_user_id is not None:
        repair.assigned_to_user_id = payload.assigned_to_user_id
    if payload.labor_cost is not None:
        repair.labor_cost = payload.labor_cost
        repair.total_cost = repair.labor_cost + repair.parts_cost

    db.commit()
    db.refresh(repair)
    return repair


@router.post("/{repair_id}/parts", response_model=RepairResponse)
def add_part_to_repair(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    repair_id: UUID,
    payload: RepairPartAdd,
) -> RepairResponse:
    """
    Add a part to a repair. This consumes stock from the ledger.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.WAREHOUSE]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    repair = db.execute(
        select(Repair).where(
            Repair.id == repair_id,
            Repair.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not repair:
        raise HTTPException(status_code=404, detail="Repair not found")

    product = db.get(Product, payload.product_id)
    if not product or product.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Product not found")

    if payload.quantity > product.stock_quantity_base_units:
        raise HTTPException(status_code=400, detail="Insufficient stock for part")

    # 1. Cost snapshot
    cost = CostingService.snapshot_for_sale(db, product.id)
    line_total = (payload.quantity * cost).quantize(Decimal("0.01"))

    # 2. Deduct from ledger (REPAIR_CONSUME)
    StockService._record_movement(
        db=db,
        organization_id=current_user.organization_id,
        branch_id=repair.branch_id,
        product=product,
        movement_type=MovementType.REPAIR_CONSUME,
        qty_change=-payload.quantity,
        cost_per_base_unit=cost,
        reference_type="Repair",
        reference_id=repair.id,
        actor_user_id=current_user.id,
    )

    # 3. Create RepairPart
    rp = RepairPart(
        organization_id=current_user.organization_id,
        repair_id=repair.id,
        product_id=payload.product_id,
        quantity=payload.quantity,
        unit_cost=cost,
        line_total=line_total,
    )
    db.add(rp)

    repair.parts_cost = (repair.parts_cost or Decimal("0")) + line_total
    repair.total_cost = (repair.labor_cost or Decimal("0")) + repair.parts_cost

    db.commit()
    db.refresh(repair)
    return repair


@router.post("/{repair_id}/deliver", response_model=RepairResponse)
def deliver_repair(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    repair_id: UUID,
    payload: RepairDeliverRequest,
) -> RepairResponse:
    """Mark a repair as delivered. Records amount paid."""
    if current_user.role not in [Role.OWNER, Role.MANAGER, Role.CASHIER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    repair = db.execute(
        select(Repair).where(
            Repair.id == repair_id,
            Repair.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not repair:
        raise HTTPException(status_code=404, detail="Repair not found")

    if repair.status == RepairStatus.DELIVERED:
        raise HTTPException(status_code=400, detail="Repair already delivered")

    repair.status = RepairStatus.DELIVERED
    repair.delivered_at = datetime.now(timezone.utc)
    repair.amount_paid = payload.amount_paid

    # Free the serial back to IN_STOCK (repaired)
    if repair.serial_number_id:
        serial = db.get(SerialNumber, repair.serial_number_id)
        if serial:
            serial.status = "IN_STOCK"

    db.commit()
    db.refresh(repair)
    return repair


@router.get("", response_model=list[RepairResponse])
def list_repairs(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
):
    """List all repairs for the organization."""
    stmt = (
        select(Repair)
        .where(Repair.organization_id == current_user.organization_id)
        .order_by(Repair.received_at.desc())
    )
    return db.execute(stmt).scalars().all()