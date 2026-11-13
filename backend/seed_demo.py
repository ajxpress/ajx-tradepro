"""
Seed demo data for AJX TRADEPRO.

Creates a demo HARDWARE organization with:
  - 2 branches (Main + Store/Warehouse)
  - 1 OWNER user (demo-owner@demo-hardware.com / DemoOwner123!)
  - 3 products (with price tiers)
  - 2 suppliers

Usage (Windows CMD, from backend\ with .venv activated):
    python seed_demo.py

Idempotent: if the demo-hardware slug already exists, exits with a message.
"""
from __future__ import annotations

import sys
from decimal import Decimal

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Branch,
    BusinessType,
    Organization,
    OrganizationStatus,
    Product,
    ProductPriceTier,
    Role,
    Supplier,
    UnitOfMeasure,
    User,
)


DEMO_SLUG = "demo-hardware"
DEMO_ORG_NAME = "Demo Hardware Ltd"
DEMO_OWNER_EMAIL = "demo-owner@demo-hardware.com"
DEMO_OWNER_PASSWORD = "DemoOwner123!"


def seed() -> None:
    db = SessionLocal()
    try:
        # --- Idempotency check ---------------------------------------------
        existing = db.execute(
            select(Organization).where(Organization.slug == DEMO_SLUG)
        ).scalar_one_or_none()
        if existing is not None:
            print(f"[SKIP] Organization '{DEMO_SLUG}' already exists. Nothing to do.")
            return

        # --- Organization ---------------------------------------------------
        org = Organization(
            name=DEMO_ORG_NAME,
            slug=DEMO_SLUG,
            business_type=BusinessType.HARDWARE,
            status=OrganizationStatus.ACTIVE,
        )
        db.add(org)
        db.flush()  # get org.id

        print(f"[OK] Organization created: {org.name} (id={org.id})")

        # --- Branches -------------------------------------------------------
        main_branch = Branch(
            organization_id=org.id,
            name="Main Shop",
            code="MAIN",
            is_warehouse=False,
            is_active=True,
        )
        store_branch = Branch(
            organization_id=org.id,
            name="Central Store",
            code="STORE",
            is_warehouse=True,
            is_active=True,
        )
        db.add_all([main_branch, store_branch])
        db.flush()
        print(f"[OK] Branches: {main_branch.name} (MAIN), {store_branch.name} (STORE)")

        # --- Owner user -----------------------------------------------------
        owner = User(
            organization_id=org.id,
            email=DEMO_OWNER_EMAIL,
            full_name="Demo Owner",
            password_hash=hash_password(DEMO_OWNER_PASSWORD),
            role=Role.OWNER,
            is_active=True,
            is_platform_admin=False,
            branch_id=main_branch.id,
        )
        db.add(owner)
        db.flush()
        print(f"[OK] Owner user: {owner.email} / {DEMO_OWNER_PASSWORD}")

        # --- Suppliers ------------------------------------------------------
        sup1 = Supplier(
            organization_id=org.id,
            name="Nairobi Wholesalers",
            contact_person="John Kamau",
            phone="+254700111222",
            email="sales@nairobwholesalers.co.ke",
            is_active=True,
        )
        sup2 = Supplier(
            organization_id=org.id,
            name="Mombasa Cable Co",
            contact_person="Amina Hassan",
            phone="+254700333444",
            email="orders@mombasacable.co.ke",
            is_active=True,
        )
        db.add_all([sup1, sup2])
        db.flush()
        print(f"[OK] Suppliers: {sup1.name}, {sup2.name}")

        # --- Products -------------------------------------------------------
        # 1. Green Cable 1.5mm — sold by the metre, bought by the roll (100m)
        p_cable = Product(
            organization_id=org.id,
            name="Green Cable 1.5mm",
            sku="CABLE-GRN-1.5",
            base_unit=UnitOfMeasure.M,
            quantity_precision=2,
            buying_unit_name="Roll",
            units_per_buying_unit=Decimal("100"),
            buying_cost_per_unit=Decimal("8000.00"),
            is_serialized=False,
            warranty_period_days=0,
            tax_rate=Decimal("0.1600"),
            reorder_level=Decimal("50"),
            stock_quantity_base_units=Decimal("0"),
            is_active=True,
        )
        # 2. Philips LED Bulb 9W — sold by the piece, bought by the carton (24)
        p_bulb = Product(
            organization_id=org.id,
            name="Philips LED Bulb 9W",
            sku="LED-PHL-9W",
            base_unit=UnitOfMeasure.PCS,
            quantity_precision=0,
            buying_unit_name="Carton",
            units_per_buying_unit=Decimal("24"),
            buying_cost_per_unit=Decimal("1200.00"),
            is_serialized=False,
            warranty_period_days=90,
            tax_rate=Decimal("0.1600"),
            reorder_level=Decimal("10"),
            stock_quantity_base_units=Decimal("0"),
            is_active=True,
        )
        # 3. Samsung A15 — serialized phone, warranty 365 days
        p_phone = Product(
            organization_id=org.id,
            name="Samsung A15",
            sku="PHONE-SAM-A15",
            base_unit=UnitOfMeasure.PCS,
            quantity_precision=0,
            buying_unit_name="Piece",
            units_per_buying_unit=Decimal("1"),
            buying_cost_per_unit=Decimal("18000.00"),
            is_serialized=True,
            warranty_period_days=365,
            tax_rate=Decimal("0.1600"),
            reorder_level=Decimal("2"),
            stock_quantity_base_units=Decimal("0"),
            is_active=True,
        )
        db.add_all([p_cable, p_bulb, p_phone])
        db.flush()

        # --- Price tiers ----------------------------------------------------
        tiers = [
            # Cable: Meter (default) + Roll (bulk)
            ProductPriceTier(
                organization_id=org.id,
                product_id=p_cable.id,
                tier_name="Meter",
                base_unit_quantity=Decimal("1"),
                price=Decimal("80.00"),
                is_default=True,
                sort_order=0,
                is_active=True,
            ),
            ProductPriceTier(
                organization_id=org.id,
                product_id=p_cable.id,
                tier_name="Roll",
                base_unit_quantity=Decimal("100"),
                price=Decimal("8000.00"),
                is_default=False,
                sort_order=1,
                is_active=True,
            ),
            # Bulb: Piece (default) + Carton (bulk, 24 pcs @ 55 = 1320)
            ProductPriceTier(
                organization_id=org.id,
                product_id=p_bulb.id,
                tier_name="Piece",
                base_unit_quantity=Decimal("1"),
                price=Decimal("65.00"),
                is_default=True,
                sort_order=0,
                is_active=True,
            ),
            ProductPriceTier(
                organization_id=org.id,
                product_id=p_bulb.id,
                tier_name="Carton",
                base_unit_quantity=Decimal("24"),
                price=Decimal("1320.00"),
                is_default=False,
                sort_order=1,
                is_active=True,
            ),
            # Phone: Piece only
            ProductPriceTier(
                organization_id=org.id,
                product_id=p_phone.id,
                tier_name="Piece",
                base_unit_quantity=Decimal("1"),
                price=Decimal("22000.00"),
                is_default=True,
                sort_order=0,
                is_active=True,
            ),
        ]
        db.add_all(tiers)
        db.flush()

        db.commit()

        # --- Summary --------------------------------------------------------
        print("\n" + "=" * 60)
        print("DEMO SEED COMPLETE")
        print("=" * 60)
        print(f"Organization : {org.name} (slug={org.slug})")
        print(f"Branches     : MAIN (Main Shop), STORE (Central Store)")
        print(f"Owner login  : {DEMO_OWNER_EMAIL}")
        print(f"Owner pwd    : {DEMO_OWNER_PASSWORD}")
        print(f"Suppliers    : {sup1.name}, {sup2.name}")
        print("Products     :")
        print("  1. Green Cable 1.5mm — M, Roll=100m @ KES 8000, sell KES 80/m")
        print("  2. Philips LED Bulb 9W — PCS, Carton=24 @ KES 1200, sell KES 65/pc")
        print("  3. Samsung A15 — PCS serialized, warranty 365d, sell KES 22000")
        print("=" * 60)

    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"[FAIL] Seed aborted: {exc}", file=sys.stderr)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()