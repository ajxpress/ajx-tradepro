from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.models.subscription_invoice import SubscriptionInvoice


# Flat monthly subscription amount for all tenants (Phase 8 MVP)
MONTHLY_SUBSCRIPTION_KES = Decimal("5000.00")
GRACE_PERIOD_DAYS = 7


class SubscriptionService:
    @staticmethod
    def generate_monthly_invoice(db: Session, organization_id: UUID) -> SubscriptionInvoice:
        """
        Generate the next month's invoice for an organization.
        Idempotent: if an invoice for the current period already exists, return it.
        """
        org = db.get(Organization, organization_id)
        if not org:
            raise ValueError(f"Organization {organization_id} not found")

        now = datetime.now(timezone.utc)
        period_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        
        # End of month
        if period_start.month == 12:
            period_end = period_start.replace(year=period_start.year + 1, month=1)
        else:
            period_end = period_start.replace(month=period_start.month + 1)
            
        due_date = period_start + timedelta(days=7)  # Due 7 days into the month

        period_label = period_start.strftime("%Y%m")
        invoice_number = f"SUB-{period_label}-{str(organization_id)[:8]}"

        # Idempotent: return existing invoice if present
        existing = db.execute(
            select(SubscriptionInvoice).where(
                SubscriptionInvoice.organization_id == organization_id,
                SubscriptionInvoice.invoice_number == invoice_number,
            )
        ).scalar_one_or_none()
        if existing:
            return existing

        invoice = SubscriptionInvoice(
            organization_id=organization_id,
            invoice_number=invoice_number,
            period_start=period_start,
            period_end=period_end,
            due_date=due_date,
            amount=MONTHLY_SUBSCRIPTION_KES,
            currency="KES",
            status="PENDING",
        )
        db.add(invoice)

        # Set grace_period_ends_at on the org if not already set
        if org.grace_period_ends_at is None:
            org.grace_period_ends_at = due_date + timedelta(days=GRACE_PERIOD_DAYS)

        db.commit()
        db.refresh(invoice)
        return invoice

    @staticmethod
    def is_org_locked(db: Session, org: Organization) -> bool:
        """
        An org is locked if:
        - It has a PENDING invoice
        - AND grace_period_ends_at has passed
        """
        now = datetime.now(timezone.utc)

        # Safety: handle both enum and string for org.status
        status_str = org.status.value if hasattr(org.status, "value") else str(org.status)
        if status_str == "SUSPENDED":
            return True

        if org.grace_period_ends_at:
            grace = org.grace_period_ends_at
            
            # Safety check for naive datetimes from the DB
            if grace.tzinfo is None:
                grace = grace.replace(tzinfo=timezone.utc)
                
            if grace < now:
                # Check if there's still a PENDING invoice
                pending = db.execute(
                    select(SubscriptionInvoice).where(
                        SubscriptionInvoice.organization_id == org.id,
                        SubscriptionInvoice.status == "PENDING",
                    )
                ).scalar_one_or_none()
                if pending:
                    return True

        return False

    @staticmethod
    def get_unpaid_invoice(db: Session, org: Organization) -> Optional[SubscriptionInvoice]:
        return db.execute(
            select(SubscriptionInvoice)
            .where(
                SubscriptionInvoice.organization_id == org.id,
                SubscriptionInvoice.status == "PENDING",
            )
            .order_by(SubscriptionInvoice.due_date.asc())
        ).scalar_one_or_none()

    @staticmethod
    def mark_invoice_paid(
        db: Session,
        invoice: SubscriptionInvoice,
        payment_reference: str,
        mpesa_receipt: Optional[str] = None,
    ) -> SubscriptionInvoice:
        invoice.status = "PAID"
        invoice.paid_at = datetime.now(timezone.utc)
        invoice.payment_reference = payment_reference
        invoice.mpesa_receipt = mpesa_receipt

        # Clear grace period on the org
        org = db.get(Organization, invoice.organization_id)
        if org:
            org.grace_period_ends_at = None

        db.commit()
        db.refresh(invoice)
        return invoice