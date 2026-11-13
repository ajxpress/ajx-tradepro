from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import deps
from app.models.enums import Role
from app.models.subscription_invoice import SubscriptionInvoice
from app.models.user import User
from app.schemas.subscription import (
    InvoiceResponse,
    PayInvoiceRequest,
    PayInvoiceResponse,
    SubscriptionStatusResponse,
)
from app.services.subscription import SubscriptionService

router = APIRouter(prefix="/subscription", tags=["subscription"])


@router.get("/status", response_model=SubscriptionStatusResponse)
def get_status(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> SubscriptionStatusResponse:
    """Current subscription status for the caller's organization."""
    org = current_user.organization
    if not org:
        raise HTTPException(status_code=400, detail="User has no organization")

    is_locked = SubscriptionService.is_org_locked(db, org)
    unpaid = SubscriptionService.get_unpaid_invoice(db, org)

    days_until = None
    if org.grace_period_ends_at:
        delta = org.grace_period_ends_at - datetime.now(timezone.utc)
        days_until = max(delta.days, 0)

    return SubscriptionStatusResponse(
        organization_status=org.status.value if hasattr(org.status, "value") else str(org.status),
        is_locked=is_locked,
        days_until_lockout=days_until,
        grace_period_ends_at=org.grace_period_ends_at.isoformat() if org.grace_period_ends_at else None,
        unpaid_invoice_id=unpaid.id if unpaid else None,
        unpaid_amount=unpaid.amount if unpaid else None,
    )


@router.post("/invoices/generate", response_model=InvoiceResponse, status_code=201)
def generate_invoice(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> InvoiceResponse:
    """Generate the current month's invoice. Idempotent."""
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owner can generate invoices")

    invoice = SubscriptionService.generate_monthly_invoice(
        db, current_user.organization_id
    )
    return invoice


@router.get("/invoices", response_model=list[InvoiceResponse])
def list_invoices(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
) -> list[InvoiceResponse]:
    """All subscription invoices for the caller's org."""
    rows = db.execute(
        select(SubscriptionInvoice)
        .where(SubscriptionInvoice.organization_id == current_user.organization_id)
        .order_by(SubscriptionInvoice.due_date.desc())
    ).scalars().all()
    return rows


@router.post("/pay/{invoice_id}", response_model=PayInvoiceResponse)
def pay_invoice(
    *,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(deps.get_current_user),
    invoice_id: UUID,
    payload: PayInvoiceRequest,
) -> PayInvoiceResponse:
    """
    Initiate M-Pesa payment for a subscription invoice.

    NOTE: In production, this would trigger the STK push via Daraja API.
    For Phase 8 MVP, we simulate a successful payment immediately.
    The real integration lands when we wire the webhook (Phase 4b/8b).
    """
    if current_user.role != Role.OWNER:
        raise HTTPException(status_code=403, detail="Only owner can pay invoices")

    invoice = db.execute(
        select(SubscriptionInvoice).where(
            SubscriptionInvoice.id == invoice_id,
            SubscriptionInvoice.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()

    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    if invoice.status == "PAID":
        return PayInvoiceResponse(
            invoice_id=invoice.id,
            status="PAID",
            message="Already paid",
        )

    # Simulate: mark paid (real impl would await webhook)
    SubscriptionService.mark_invoice_paid(
        db,
        invoice,
        payment_reference=payload.idempotency_key,
        mpesa_receipt="SIMULATED-" + payload.idempotency_key[:12],
    )

    return PayInvoiceResponse(
        invoice_id=invoice.id,
        status="PAID",
        message="Payment received. Subscription extended.",
    )