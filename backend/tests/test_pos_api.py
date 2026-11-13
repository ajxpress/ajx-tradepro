import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order, SaleItem
from app.models.enums import MovementType, OrderStatus, SerialStatus
from app.models.serial_number import SerialNumber


def _setup_pos(client, db, org, owner):
    """Helper: creates branch, product, tier, and returns headers + IDs."""
    branch = Branch(organization_id=org.id, name="Main", code="MAIN-POS")
    db.add(branch)
    db.commit()
    db.refresh(branch)

    product = Product(
        organization_id=org.id,
        name="Test POS Cable",
        sku="POS-CABLE-01",
        base_unit="M",
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("100"),
        tax_rate=Decimal("0.16"),
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=product.id,
        tier_name="Meter",
        base_unit_quantity=Decimal("1.0"),
        price=Decimal("80.00"),
        is_default=True,
    )
    db.add(tier)
    db.commit()
    db.refresh(tier)

    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    # Need to re-fetch owner so branch_id is set (login sets it from db)
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    return branch, product, tier, headers


def test_full_pos_cash_flow(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Full POS flow: checkout → pay cash → get receipt.
    """
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)

    # --- 1. CHECKOUT ---
    checkout_payload = {
        "cart_session_id": "test-session-001",
        "discount_total": "0",
        "items": [
            {
                "product_id": str(product.id),
                "tier_id": str(tier.id),
                "quantity": "20.0"
            }
        ]
    }
    resp = client.post("/api/v1/pos/checkout", json=checkout_payload, headers=headers)
    assert resp.status_code == 200, resp.text
    checkout_data = resp.json()
    
    assert checkout_data["status"] == "PENDING_PAYMENT"
    assert checkout_data["order_code"].startswith("ORD-")
    # 20m @ 80/m = 1600 subtotal
    # 16% tax = 256
    # Total = 1856
    assert Decimal(checkout_data["subtotal"]) == Decimal("1600.00")
    assert Decimal(checkout_data["tax_total"]) == Decimal("256.00")
    assert Decimal(checkout_data["total"]) == Decimal("1856.00")
    order_id = checkout_data["order_id"]

    # --- 2. PAY CASH ---
    pay_payload = {
        "method": "CASH",
        "amount": "2000.00",  # overpay to test change
        "idempotency_key": "test-idem-key-001"
    }
    resp = client.post(f"/api/v1/pos/orders/{order_id}/pay", json=pay_payload, headers=headers)
    assert resp.status_code == 200, resp.text
    payment_data = resp.json()
    
    assert payment_data["status"] == "CONFIRMED"
    # Change = 2000 - 1856 = 144
    assert Decimal(payment_data["change_given"]) == Decimal("144.00")

    # --- 3. VERIFY STOCK DEDUCTED ---
    db.expire_all()
    db.refresh(product)
    # Was 100m, sold 20m, now 80m
    assert product.stock_quantity_base_units == Decimal("80.000000"), \
        f"Expected 80, got {product.stock_quantity_base_units}"

    # Verify SALE movement in ledger
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.product_id == product.id,
        InventoryMovement.movement_type == MovementType.SALE
    ).all()
    assert len(movements) == 1
    assert movements[0].base_qty_change == Decimal("-20.000000")

    # --- 4. GET RECEIPT ---
    resp = client.get(f"/api/v1/pos/orders/{order_id}/receipt", headers=headers)
    assert resp.status_code == 200, resp.text
    receipt = resp.json()
    
    assert receipt["order_code"].startswith("ORD-")
    assert len(receipt["lines"]) == 1
    assert receipt["lines"][0]["product_name"] == "Test POS Cable"
    assert receipt["lines"][0]["tier_name"] == "Meter"
    assert Decimal(receipt["total"]) == Decimal("1856.00")
    assert Decimal(receipt["paid"]) == Decimal("2000.00")
    assert Decimal(receipt["change"]) == Decimal("144.00")
    assert receipt["payment_method"] == "CASH"


def test_insufficient_stock_blocks_checkout(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Try to sell more stock than exists. Should fail at checkout.
    """
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)

    checkout_payload = {
        "cart_session_id": "test-session-002",
        "discount_total": "0",
        "items": [
            {
                "product_id": str(product.id),
                "tier_id": str(tier.id),
                "quantity": "500.0"  # Only 100 in stock
            }
        ]
    }
    resp = client.post("/api/v1/pos/checkout", json=checkout_payload, headers=headers)
    assert resp.status_code == 400
    assert "insufficient stock" in resp.json()["detail"].lower()


def test_idempotent_payment(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Call /pay twice with the same idempotency_key. Should NOT charge twice.
    """
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)

    checkout_payload = {
        "cart_session_id": "test-session-003",
        "discount_total": "0",
        "items": [{
            "product_id": str(product.id),
            "tier_id": str(tier.id),
            "quantity": "10.0"
        }]
    }
    resp = client.post("/api/v1/pos/checkout", json=checkout_payload, headers=headers)
    order_id = resp.json()["order_id"]

    pay_payload = {
        "method": "CASH",
        "amount": "2000.00",
        "idempotency_key": "idem-key-shared-001"
    }

    # First pay
    resp1 = client.post(f"/api/v1/pos/orders/{order_id}/pay", json=pay_payload, headers=headers)
    assert resp1.status_code == 200
    payment_id_1 = resp1.json()["payment_id"]

    # Second pay with same key (simulating duplicate)
    resp2 = client.post(f"/api/v1/pos/orders/{order_id}/pay", json=pay_payload, headers=headers)
    assert resp2.status_code == 200
    payment_id_2 = resp2.json()["payment_id"]

    # Same payment ID → idempotency worked
    assert payment_id_1 == payment_id_2


def test_serialized_product_sale(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Sell a serialized phone. Requires a serial number, marks it SOLD.
    """
    org, owner = two_orgs_with_owners[0]

    branch = Branch(organization_id=org.id, name="Main", code="MAIN-SER")
    db.add(branch)
    db.commit()

    phone = Product(
        organization_id=org.id,
        name="Test Phone",
        sku="PHONE-001",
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

    serial = SerialNumber(
        organization_id=org.id,
        branch_id=branch.id,
        product_id=phone.id,
        serial_number="IMEI-TEST-123456",
        status=SerialStatus.IN_STOCK,
        cost_price=Decimal("18000.00"),  # <--- ADD THIS
    )
    db.add(serial)

    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=phone.id,
        tier_name="Piece",
        base_unit_quantity=Decimal("1"),
        price=Decimal("22000.00"),
    )
    db.add(tier)
    db.commit()

    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    checkout_payload = {
        "cart_session_id": "test-session-004",
        "discount_total": "0",
        "items": [{
            "product_id": str(phone.id),
            "tier_id": str(tier.id),
            "quantity": "1.0",
            "serial_number": "IMEI-TEST-123456"
        }]
    }
    resp = client.post("/api/v1/pos/checkout", json=checkout_payload, headers=headers)
    assert resp.status_code == 200, resp.text
    order_id = resp.json()["order_id"]

    resp = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH",
        "amount": "22000.00",
        "idempotency_key": "idem-phone-001"
    }, headers=headers)
    assert resp.status_code == 200, resp.text

    # Verify serial is now SOLD and linked to sale_item
    db.expire_all()
    db.refresh(serial)
    assert serial.status == SerialStatus.SOLD
    assert serial.sale_item_id is not None
    assert serial.warranty_end_date is not None


def test_serial_required_for_serialized_product(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Try to sell a serialized product without providing a serial. Should fail.
    """
    org, owner = two_orgs_with_owners[0]
    
    branch = Branch(organization_id=org.id, name="Main", code="MAIN-SER2")
    db.add(branch)
    db.commit()

    phone = Product(
        organization_id=org.id,
        name="Test Phone No Serial",
        sku="PHONE-002",
        base_unit="PCS",
        units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("18000.00"),
        stock_quantity_base_units=Decimal("1"),
        is_serialized=True,
    )
    db.add(phone)
    db.commit()

    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=phone.id,
        tier_name="Piece",
        base_unit_quantity=Decimal("1"),
        price=Decimal("22000.00"),
    )
    db.add(tier)
    db.commit()

    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    checkout_payload = {
        "cart_session_id": "test-session-005",
        "discount_total": "0",
        "items": [{
            "product_id": str(phone.id),
            "tier_id": str(tier.id),
            "quantity": "1.0"
            # No serial_number provided
        }]
    }
    resp = client.post("/api/v1/pos/checkout", json=checkout_payload, headers=headers)
    assert resp.status_code == 400
    assert "serial" in resp.json()["detail"].lower()