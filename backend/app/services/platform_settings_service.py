"""Platform-wide settings service.

Manages the singleton PlatformSettings row (M-Pesa receiver config) and
builds human-readable payment instructions for tenants.
"""

from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.subscription import PlatformSettings


# Defaults used if the table is empty
DEFAULT_PAYMENT_METHOD = "TILL"
DEFAULT_PAYMENT_NAME = "AJX TRADEPRO"
DEFAULT_PAYMENT_NUMBER = "400200"
DEFAULT_CANCELLATION_HOURS = 72


def get_platform_settings(
    db: Session,
    create_if_missing: bool = True,
) -> PlatformSettings | None:
    settings = db.scalar(select(PlatformSettings).order_by(PlatformSettings.id.asc()))
    if settings:
        return settings
    if not create_if_missing:
        return None

    settings = PlatformSettings(
        mpesa_method=DEFAULT_PAYMENT_METHOD,
        mpesa_display_name=DEFAULT_PAYMENT_NAME,
        mpesa_number=DEFAULT_PAYMENT_NUMBER,
        mpesa_account_number=None,
        mpesa_instructions=None,
        payment_cancellation_hours=DEFAULT_CANCELLATION_HOURS,
    )
    db.add(settings)
    db.flush()
    return settings


def build_payment_instructions(
    settings: PlatformSettings,
    amount: Decimal | float | None = None,
    duration_days: int | None = None,
) -> dict:
    """Build a payment instruction payload for the frontend."""
    method = (settings.mpesa_method or "TILL").upper()

    if method == "POCHI":
        method_label = "Pochi La Biashara"
        method_menu = "M-Pesa → Send Money → Pochi La Biashara"
    elif method == "PAYBILL":
        method_label = "Paybill"
        method_menu = "M-Pesa → Lipa na M-Pesa → Pay Bill"
    else:
        method_label = "Buy Goods (Till)"
        method_menu = "M-Pesa → Lipa na M-Pesa → Buy Goods and Services"

    if settings.mpesa_instructions:
        instruction = settings.mpesa_instructions
    else:
        parts = []
        if amount is not None:
            parts.append(f"Send Ksh {float(amount):,.2f} via {method_menu}.")
        else:
            parts.append(f"Pay via {method_menu}.")

        if method == "PAYBILL":
            parts.append(f"Paybill number: {settings.mpesa_number}.")
            if settings.mpesa_account_number:
                parts.append(f"Account number: {settings.mpesa_account_number}.")
        else:
            parts.append(f"Number: {settings.mpesa_number}.")

        parts.append(f"Name: {settings.mpesa_display_name}.")
        parts.append("Then submit the M-Pesa transaction code for verification.")
        instruction = " ".join(parts)

    return {
        "method": method,
        "method_label": method_label,
        "method_menu": method_menu,
        "name": settings.mpesa_display_name,
        "number": settings.mpesa_number,
        "account_number": settings.mpesa_account_number,
        "amount": float(amount) if amount is not None else None,
        "duration_days": duration_days,
        "instruction": instruction,
        "cancellation_hours": settings.payment_cancellation_hours,
    }