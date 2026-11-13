from datetime import date
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import RepairStatus, SerialStatus
from app.models.product import Product
from app.models.repair import Repair
from app.models.serial_number import SerialNumber
from app.models.user import User

router = APIRouter(prefix="/warranty", tags=["warranty"])


# -----------------------------------------------------------------------------
# Response Schemas (inline for this endpoint)
# -----------------------------------------------------------------------------
class RepairHistoryItem(BaseModel):
    repair_number: str
    reported_issue: str
    status: RepairStatus
    is_under_warranty: bool
    received_at: str  # ISO
    delivered_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class WarrantyLookupResponse(BaseModel):
    serial_number: str
    product_name: str
    serial_status: SerialStatus
    sale_date: Optional[str] = None
    warranty_start_date: Optional[str] = None
    warranty_end_date: Optional[str] = None
    is_under_warranty: bool = False
    days_remaining: Optional[int] = None
    repairs: List[RepairHistoryItem] = []

    model_config = ConfigDict(from_attributes=True)


@router.get("/lookup/{serial}", response_model=WarrantyLookupResponse)
def warranty_lookup(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    serial: str,
) -> WarrantyLookupResponse:
    """
    Look up a serial number and return its warranty status and repair history.
    Scoped to the caller's organization.
    """
    sn = db.execute(
        select(SerialNumber).where(
            SerialNumber.organization_id == current_user.organization_id,
            SerialNumber.serial_number == serial,
        )
    ).scalar_one_or_none()

    if not sn:
        raise HTTPException(status_code=404, detail="Serial number not found")

    product = db.get(Product, sn.product_id)

    # Warranty status
    today = date.today()
    is_under = False
    days_left = None
    if sn.warranty_end_date:
        end_date = sn.warranty_end_date
        if hasattr(end_date, "date"):
            end_date = end_date.date()
        is_under = end_date >= today
        days_left = (end_date - today).days

    # Repair history
    repairs = db.execute(
        select(Repair)
        .where(
            Repair.organization_id == current_user.organization_id,
            Repair.serial_number_id == sn.id,
        )
        .order_by(Repair.received_at.desc())
    ).scalars().all()

    return WarrantyLookupResponse(
        serial_number=sn.serial_number,
        product_name=product.name if product else "Unknown",
        serial_status=sn.status,
        sale_date=sn.created_at.isoformat() if sn.created_at else None,
        warranty_start_date=sn.warranty_start_date.isoformat() if sn.warranty_start_date else None,
        warranty_end_date=sn.warranty_end_date.isoformat() if sn.warranty_end_date else None,
        is_under_warranty=is_under,
        days_remaining=days_left,
        repairs=[
            RepairHistoryItem(
                repair_number=r.repair_number,
                reported_issue=r.reported_issue,
                status=r.status,
                is_under_warranty=r.is_under_warranty,
                received_at=r.received_at.isoformat(),
                delivered_at=r.delivered_at.isoformat() if r.delivered_at else None,
            )
            for r in repairs
        ],
    )