from decimal import Decimal
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.audit_log import AuditAction
from app.models.branch import Branch
from app.models.enums import MovementType, Role
from app.models.product import Product
from app.models.user import User
from app.models.wastage import WastageLog
from app.schemas.wastage import WastageCreate, WastageResponse
from app.services.audit import log_audit
from app.services.costing import CostingService
from app.services.stock import StockService

router = APIRouter(prefix="/wastage", tags=["wastage"])


@router.post("", response_model=WastageResponse, status_code=status.HTTP_201_CREATED)
def create_wastage(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    payload: WastageCreate,
) -> WastageResponse:
    """
    Log a wastage event. Deducts stock and records financial loss.
    """
    if current_user.role not in [Role.OWNER, Role.MANAGER]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    branch = db.get(Branch, payload.branch_id)
    if not branch or branch.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Branch not found")

    product = db.get(Product, payload.product_id)
    if not product or product.organization_id != current_user.organization_id:
        raise HTTPException(status_code=404, detail="Product not found")

    # 1. Get current cost snapshot for accurate financial loss
    cost_per_base = CostingService.snapshot_for_sale(db, product.id)
    financial_loss = (payload.base_unit_quantity * cost_per_base).quantize(Decimal("0.01"))

    # 2. Deduct stock from ledger
    StockService._record_movement(
        db=db,
        organization_id=current_user.organization_id,
        branch_id=branch.id,
        product=product,
        movement_type=MovementType.WASTAGE,
        qty_change=-payload.base_unit_quantity,
        cost_per_base_unit=cost_per_base,
        reference_type="Wastage",
        actor_user_id=current_user.id,
        reason=payload.reason_note or payload.reason_category.value,
    )

    # 3. Create the wastage log
    wastage = WastageLog(
        organization_id=current_user.organization_id,
        branch_id=branch.id,
        product_id=product.id,
        base_unit_quantity=payload.base_unit_quantity,
        cost_per_base_unit_snapshot=cost_per_base,
        financial_loss=financial_loss,
        reason_category=payload.reason_category,
        reason_note=payload.reason_note,
        actor_user_id=current_user.id,
        approval_status="APPROVED",
        approved_by_user_id=current_user.id,
    )
    db.add(wastage)

    log_audit(
        db,
        action=AuditAction.WASTAGE,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        entity_type="WastageLog",
        entity_id=str(wastage.id),
        description=f"Wastage recorded — {wastage.base_unit_quantity} units, KES {wastage.financial_loss} loss ({wastage.reason_category.value})",
    )

    db.commit()
    db.refresh(wastage)
    
    # Return with product name included
    return WastageResponse(
        id=wastage.id,
        organization_id=wastage.organization_id,
        branch_id=wastage.branch_id,
        product_id=wastage.product_id,
        product_name=product.name,
        base_unit_quantity=wastage.base_unit_quantity,
        cost_per_base_unit_snapshot=wastage.cost_per_base_unit_snapshot,
        financial_loss=wastage.financial_loss,
        reason_category=wastage.reason_category,
        reason_note=wastage.reason_note,
        approval_status=wastage.approval_status,
        created_at=wastage.created_at,
    )


@router.get("", response_model=List[WastageResponse])
def list_wastage(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> List[WastageResponse]:
    stmt = (
        select(WastageLog, Product.name.label("product_name"))
        .join(Product, Product.id == WastageLog.product_id)
        .where(WastageLog.organization_id == current_user.organization_id)
        .order_by(WastageLog.created_at.desc())
    )
    rows = db.execute(stmt).all()

    return [
        WastageResponse(
            id=w.id,
            organization_id=w.organization_id,
            branch_id=w.branch_id,
            product_id=w.product_id,
            product_name=product_name,
            base_unit_quantity=w.base_unit_quantity,
            cost_per_base_unit_snapshot=w.cost_per_base_unit_snapshot,
            financial_loss=w.financial_loss,
            reason_category=w.reason_category,
            reason_note=w.reason_note,
            approval_status=w.approval_status,
            created_at=w.created_at,
        )
        for w, product_name in rows
    ]