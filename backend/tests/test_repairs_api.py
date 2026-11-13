import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.serial_number import SerialNumber
from app.models.enums import SerialStatus, MovementType
from app.models.inventory_movement import InventoryMovement


def _setup_phone_sale(client, db, org, owner):
    """Full setup: branch, phone product, IMEI, tier, sale, so we have a warrantied sale."""
    branch = Branch(organization_id=org.id, name="Main", code="REP-MAIN")
    db.add(branch)
    db.commit()
    db.refresh(branch)

    # Phone product
    phone = Product(
        organization_id=org.id,
        name="Samsung A15",
        sku="REP-PHONE-01",
        base_unit="PCS",
        buying_unit_name="Piece",
        units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("18000.00"),
        stock_quantity_base_units=Decimal("1"),
        is_serialized=True,
        warranty_period_days=365,
        tax_rate=Decimal("0"),
    )
    db.add(phone)
    db.commit()
    db.refresh(phone)

    # IMEI in stock
    serial = SerialNumber(
        organization_id=org.id,
        branch_id=branch.id,
        product_id=phone.id,
        serial_number="IMEI-REP-TEST-001",
        status=SerialStatus.IN_STOCK,
        cost_price=Decimal("18000.00"),
    )
    db.add(serial)

    # Tier
    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=phone.id,
        tier_name="Piece",
        base_unit_quantity=Decimal("1"),
        price=Decimal("22000.00"),
    )
    db.add(tier)
    db.commit()

    # Login + assign branch
    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    # Fire a POS sale so the serial becomes SOLD with warranty dates
    resp = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "rep-sess-001",
        "discount_total": "0",
        "items": [{
            "product_id": str(phone.id),
            "tier_id": str(tier.id),
            "quantity": "1.0",
            "serial_number": "IMEI-REP-TEST-001"
        }]
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    order_id = resp.json()["order_id"]

    resp = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH",
        "amount": "22000.00",
        "idempotency_key": "rep-idem-001"
    }, headers=headers)
    assert resp.status_code == 200, resp.text

    db.expire_all()
    db.refresh(serial)
    assert serial.status == SerialStatus.SOLD
    assert serial.warranty_end_date is not None

    return branch, phone, serial, headers


def test_full_repair_flow(client: TestClient, db: Session, two_orgs_with_owners):
    """Sale → Repair intake → add part → deliver → verify serial back IN_STOCK."""
    org, owner = two_orgs_with_owners[0]
    branch, phone, serial, headers = _setup_phone_sale(client, db, org, owner)

    # --- 1. Create repair (warranty should auto-detect) ---
    resp = client.post("/api/v1/repairs", json={
        "branch_id": str(branch.id),
        "product_id": str(phone.id),
        "serial_number_id": str(serial.id),
        "reported_issue": "Screen not turning on",
        "notes": "Customer says dropped it",
    }, headers=headers)
    assert resp.status_code == 201, resp.text
    repair = resp.json()
    repair_id = repair["id"]

    # Assert warranty was detected (365-day warranty, just sold today)
    assert repair["is_under_warranty"] is True
    assert repair["status"] == "RECEIVED"

    # Verify serial is now IN_REPAIR
    db.expire_all()
    db.refresh(serial)
    assert serial.status == SerialStatus.IN_REPAIR

    # --- 2. Move status to IN_PROGRESS + set labor ---
    resp = client.patch(f"/api/v1/repairs/{repair_id}", json={
        "status": "IN_PROGRESS",
        "diagnosis": "Faulty display flex cable",
        "labor_cost": "500.00"
    }, headers=headers)
    assert resp.status_code == 200, resp.text

    # --- 3. Add a part (consumes stock) ---
    # First, create a "Screen" part product with stock
    screen = Product(
        organization_id=org.id,
        name="Replacement Screen",
        sku="REP-SCREEN-01",
        base_unit="PCS",
        buying_unit_name="Piece",
        units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("3000.00"),
        stock_quantity_base_units=Decimal("5"),
        tax_rate=Decimal("0"),
    )
    db.add(screen)
    db.commit()

    resp = client.post(f"/api/v1/repairs/{repair_id}/parts", json={
        "product_id": str(screen.id),
        "quantity": "1.0"
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    # parts_cost should now be 3000, labor 500, total 3500
    assert Decimal(updated["parts_cost"]) == Decimal("3000.00")
    assert Decimal(updated["labor_cost"]) == Decimal("500.00")
    assert Decimal(updated["total_cost"]) == Decimal("3500.00")

    # Verify screen stock deducted
    db.expire_all()
    db.refresh(screen)
    assert screen.stock_quantity_base_units == Decimal("4.000000")

    # Verify REPAIR_CONSUME ledger entry
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.product_id == screen.id,
        InventoryMovement.movement_type == MovementType.REPAIR_CONSUME
    ).all()
    assert len(movements) == 1
    assert movements[0].base_qty_change == Decimal("-1.000000")

    # --- 4. Deliver the repair ---
    resp = client.post(f"/api/v1/repairs/{repair_id}/deliver", json={
        "amount_paid": "3500.00"
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    final = resp.json()
    assert final["status"] == "DELIVERED"
    assert Decimal(final["amount_paid"]) == Decimal("3500.00")

    # Verify serial is back IN_STOCK
    db.expire_all()
    db.refresh(serial)
    assert serial.status == SerialStatus.IN_STOCK


def test_warranty_lookup(client: TestClient, db: Session, two_orgs_with_owners):
    """Lookup a serial and get sale + warranty + repair history."""
    org, owner = two_orgs_with_owners[0]
    branch, phone, serial, headers = _setup_phone_sale(client, db, org, owner)

    # Create + deliver a repair so history has an entry
    resp = client.post("/api/v1/repairs", json={
        "branch_id": str(branch.id),
        "product_id": str(phone.id),
        "serial_number_id": str(serial.id),
        "reported_issue": "Battery drains fast",
    }, headers=headers)
    repair_id = resp.json()["id"]
    client.patch(f"/api/v1/repairs/{repair_id}", json={
        "status": "READY", "labor_cost": "200.00"
    }, headers=headers)
    client.post(f"/api/v1/repairs/{repair_id}/deliver", json={
        "amount_paid": "200.00"
    }, headers=headers)

    # Now do the lookup
    resp = client.get("/api/v1/warranty/lookup/IMEI-REP-TEST-001", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["serial_number"] == "IMEI-REP-TEST-001"
    assert data["product_name"] == "Samsung A15"
    assert data["is_under_warranty"] is True
    assert data["days_remaining"] is not None
    assert data["days_remaining"] >= 364  # 365-day warranty, sold today
    assert len(data["repairs"]) == 1
    assert data["repairs"][0]["reported_issue"] == "Battery drains fast"
    assert data["repairs"][0]["status"] == "DELIVERED"


def test_lookup_not_found(client: TestClient, db: Session, two_orgs_with_owners):
    """Unknown IMEI returns 404."""
    org, owner = two_orgs_with_owners[0]
    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    resp = client.get("/api/v1/warranty/lookup/DOES-NOT-EXIST", headers=headers)
    assert resp.status_code == 404