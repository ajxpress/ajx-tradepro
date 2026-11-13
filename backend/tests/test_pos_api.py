import pytest
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.database import SessionLocal, get_db
from app.core.security import hash_password
from app.main import app
from app.models.branch import Branch
from app.models.customer import Customer
from app.models.enums import Role
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.product_quantity_price_tier import ProductQuantityPriceTier
from app.models.inventory_movement import InventoryMovement
from app.models.mpesa_transaction import MpesaTransaction
from app.models.order import Order, SaleItem
from app.models.payment import Payment, PaymentAllocation
from app.models.enums import MovementType, OrderStatus, SerialStatus
from app.models.serial_number import SerialNumber
from app.models.user import User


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
    order_id = UUID(checkout_data["order_id"])
    db.expire_all()
    sale_line = db.query(SaleItem).filter(SaleItem.order_id == UUID(order_id)).one()
    assert sale_line.price_type_snapshot == "RETAIL"
    assert sale_line.original_unit_price == Decimal("80.00")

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
    assert Decimal(receipt["credit_charged"]) == Decimal("0.00")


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
    order_id = UUID(resp.json()["order_id"])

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
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).all()
    assert len(movements) == 1
    duplicate_settlement = client.post(
        f"/api/v1/pos/orders/{order_id}/pay",
        json={"method": "CASH", "amount": "2000.00", "idempotency_key": "idem-key-new"},
        headers=headers,
    )
    assert duplicate_settlement.status_code == 400
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 1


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
    order_id = UUID(resp.json()["order_id"])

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
    sale_item = db.get(SaleItem, serial.sale_item_id)
    assert sale_item is not None
    assert serial.warranty_start_date == sale_item.warranty_start_date
    assert serial.warranty_end_date is not None
    assert serial.warranty_end_date == sale_item.warranty_end_date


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


def test_concurrent_settlement_deducts_stock_once(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "concurrent-settlement",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "10"}],
    }, headers=headers)
    assert checkout.status_code == 200, checkout.text
    order_id = UUID(checkout.json()["order_id"])

    original_override = app.dependency_overrides.get(get_db)

    def independent_db():
        session = SessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = independent_db
    try:
        def settle(idempotency_key: str):
            with TestClient(app) as request_client:
                return request_client.post(
                    f"/api/v1/pos/orders/{order_id}/pay",
                    json={
                        "method": "CASH",
                        "amount": checkout.json()["total"],
                        "idempotency_key": idempotency_key,
                    },
                    headers=headers,
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(settle, ["concurrent-pay-a", "concurrent-pay-b"]))
    finally:
        if original_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = original_override

    assert sorted(response.status_code for response in responses) == [200, 400]
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 1
    db.expire_all()
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("90.000000")


def test_partial_payment_then_final_payment_deducts_stock_once(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "partial-payment",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "20"}],
    }, headers=headers)
    order_id = UUID(checkout.json()["order_id"])

    first = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH", "amount": "500.00", "idempotency_key": "partial-cash-a",
    }, headers=headers)
    assert first.status_code == 200
    db.expire_all()
    order = db.get(Order, order_id)
    assert order.status == OrderStatus.PARTIALLY_PAID
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 0

    second = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH", "amount": "1356.00", "idempotency_key": "partial-cash-b",
    }, headers=headers)
    assert second.status_code == 200
    db.expire_all()
    assert db.get(Order, order_id).status == OrderStatus.PAID
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 1


def test_credit_allocation_is_not_receipted_as_cash(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    customer = Customer(
        organization_id=org.id,
        name="Credit Customer",
        credit_limit=Decimal("5000.00"),
    )
    db.add(customer)
    db.commit()
    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "credit-receipt",
        "customer_id": str(customer.id),
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}],
    }, headers=headers)
    order_id = UUID(checkout.json()["order_id"])
    total = Decimal(checkout.json()["total"])

    response = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "ON_ACCOUNT", "amount": str(total), "idempotency_key": "credit-sale-a",
    }, headers=headers)
    assert response.status_code == 200, response.text
    receipt = client.get(f"/api/v1/pos/orders/{order_id}/receipt", headers=headers)
    assert receipt.status_code == 200
    assert Decimal(receipt.json()["paid"]) == Decimal("0.00")
    assert Decimal(receipt.json()["credit_charged"]) == total
    assert Decimal(db.get(Customer, customer.id).store_credit_balance) == total


def test_manual_mpesa_reference_settles_once(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "manual-mpesa-reference",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}],
    }, headers=headers)
    order_id = UUID(checkout.json()["order_id"])
    payment_payload = {
        "method": "MPESA",
        "amount": checkout.json()["total"],
        "payment_reference": "KLM1234567",
        "idempotency_key": "manual-mpesa-client-key",
    }
    first = client.post(f"/api/v1/pos/orders/{order_id}/pay", json=payment_payload, headers=headers)
    repeated = client.post(
        f"/api/v1/pos/orders/{order_id}/pay",
        json={**payment_payload, "idempotency_key": "client-retry-key"},
        headers=headers,
    )
    assert first.status_code == repeated.status_code == 200
    assert first.json()["payment_id"] == repeated.json()["payment_id"]
    db.expire_all()
    assert db.get(Order, order_id).status == OrderStatus.PAID
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 1
    receipt = client.get(f"/api/v1/pos/orders/{order_id}/receipt", headers=headers)
    assert receipt.status_code == 200
    assert receipt.json()["payment_method"] == "MPESA"


def test_cancelled_checkout_releases_reserved_serial(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch = Branch(organization_id=org.id, name="Cancel", code="CANCEL-SER")
    db.add(branch)
    phone = Product(
        organization_id=org.id,
        name="Reserved Phone",
        sku="CANCEL-PHONE-01",
        base_unit="PCS",
        units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("100.00"),
        stock_quantity_base_units=Decimal("1"),
        is_serialized=True,
        warranty_period_days=365,
    )
    db.add(phone)
    db.flush()
    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=phone.id,
        tier_name="Piece",
        base_unit_quantity=Decimal("1"),
        price=Decimal("150.00"),
    )
    serial = SerialNumber(
        organization_id=org.id,
        branch_id=branch.id,
        product_id=phone.id,
        serial_number="IMEI-CANCEL-001",
        status=SerialStatus.IN_STOCK,
        cost_price=Decimal("100.00"),
    )
    db.add_all([tier, serial])
    db.commit()
    login = client.post("/api/v1/auth/login", json={"email": owner.email, "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "cancel-serial-reservation",
        "items": [{
            "product_id": str(phone.id),
            "tier_id": str(tier.id),
            "quantity": "1",
            "serial_number": serial.serial_number,
        }],
    }, headers=headers)
    assert checkout.status_code == 200, checkout.text
    order_id = UUID(checkout.json()["order_id"])
    db.expire_all()
    assert db.get(SerialNumber, serial.id).status == SerialStatus.RESERVED

    cancelled = client.post(f"/api/v1/pos/orders/{order_id}/cancel", headers=headers)
    assert cancelled.status_code == 200, cancelled.text
    db.expire_all()
    released = db.get(SerialNumber, serial.id)
    assert cancelled.json()["status"] == "CANCELLED"
    assert released.status == SerialStatus.IN_STOCK
    assert released.sale_item_id is None


def test_duplicate_mpesa_callbacks_do_not_settle_or_deduct_stock(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "duplicate-mpesa-callback",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}],
    }, headers=headers)
    order_id = UUID(checkout.json()["order_id"])
    transaction = MpesaTransaction(
        organization_id=org.id,
        branch_id=branch.id,
        order_id=order_id,
        phone="254700000000",
        amount=Decimal(checkout.json()["total"]),
        checkout_request_id="CHECKOUT-DUPLICATE-001",
        status="PENDING",
    )
    org.settings = {
        "mpesa_consumer_key": "test-key",
        "mpesa_consumer_secret": "test-secret",
        "mpesa_shortcode": "123456",
        "mpesa_passkey": "test-passkey",
    }
    db.add(transaction)
    db.commit()

    callback = {
        "Body": {"stkCallback": {
            "CheckoutRequestID": transaction.checkout_request_id,
            "MerchantRequestID": "MERCHANT-DUPLICATE-001",
            "ResultCode": 0,
            "ResultDesc": "The service request is processed successfully.",
            "CallbackMetadata": {"Item": [
                {"Name": "MpesaReceiptNumber", "Value": "QAB1234567"},
                {"Name": "TransactionDate", "Value": 20261113101010},
            ]},
        }},
    }
    first = client.post("/api/v1/webhooks/mpesa/stk-callback", json=callback)
    second = client.post("/api/v1/webhooks/mpesa/stk-callback", json=callback)
    assert first.status_code == second.status_code == 200
    db.expire_all()
    assert db.get(MpesaTransaction, transaction.id).mpesa_receipt_number == "QAB1234567"
    assert db.get(Order, order_id).status == OrderStatus.PENDING_PAYMENT
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 0
    assert db.query(PaymentAllocation).filter(PaymentAllocation.order_id == order_id).count() == 0

    first_poll = client.get(f"/api/v1/pos/orders/{order_id}/mpesa-status", headers=headers)
    second_poll = client.get(f"/api/v1/pos/orders/{order_id}/mpesa-status", headers=headers)
    assert first_poll.status_code == second_poll.status_code == 200
    assert first_poll.json()["status"] == second_poll.json()["status"] == "SUCCESS"
    assert db.query(InventoryMovement).filter(
        InventoryMovement.reference_id == order_id,
        InventoryMovement.movement_type == MovementType.SALE,
    ).count() == 1
    assert db.query(PaymentAllocation).filter(PaymentAllocation.order_id == order_id).count() == 1
    assert db.query(Payment).join(
        PaymentAllocation, PaymentAllocation.payment_id == Payment.id
    ).filter(PaymentAllocation.order_id == order_id).count() == 1


def test_wholesale_and_quantity_price_tiers_are_selected_by_backend(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    product.minimum_wholesale_quantity = Decimal("5")
    tier.wholesale_price = Decimal("60.00")
    db.add(ProductQuantityPriceTier(
        organization_id=org.id,
        price_tier_id=tier.id,
        price_type="WHOLESALE",
        minimum_quantity=Decimal("10"),
        unit_price=Decimal("50.00"),
    ))
    db.commit()

    below_minimum = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "wholesale-minimum",
        "price_type": "WHOLESALE",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "4"}],
    }, headers=headers)
    assert below_minimum.status_code == 400

    wholesale = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "wholesale-base",
        "price_type": "WHOLESALE",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "5"}],
    }, headers=headers)
    assert wholesale.status_code == 200, wholesale.text
    assert Decimal(wholesale.json()["subtotal"]) == Decimal("300.00")
    line = db.query(SaleItem).filter(SaleItem.order_id == UUID(wholesale.json()["order_id"])).one()
    assert line.price_type_snapshot == "WHOLESALE"
    assert line.original_unit_price == Decimal("60.00")

    quantity_break = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "wholesale-quantity-break",
        "price_type": "WHOLESALE",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "10"}],
    }, headers=headers)
    assert quantity_break.status_code == 200, quantity_break.text
    assert Decimal(quantity_break.json()["subtotal"]) == Decimal("500.00")


def test_discounts_are_server_calculated_and_historically_snapshotted(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, owner)
    response = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "discount-snapshots",
        "order_discount": {"type": "PERCENTAGE", "value": "10"},
        "items": [{
            "product_id": str(product.id),
            "tier_id": str(tier.id),
            "quantity": "2",
            "discount": {"type": "FIXED", "value": "10"},
            "unit_price": "0.01",
            "line_total": "0.02",
        }],
        "total": "0.02",
    }, headers=headers)
    assert response.status_code == 200, response.text
    order_id = UUID(response.json()["order_id"])
    assert Decimal(response.json()["subtotal"]) == Decimal("160.00")
    assert Decimal(response.json()["discount_total"]) == Decimal("25.00")
    assert Decimal(response.json()["total"]) == Decimal("156.60")

    line = db.query(SaleItem).filter(SaleItem.order_id == order_id).one()
    tier.price = Decimal("999.00")
    db.commit()
    payment = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH", "amount": "156.60", "idempotency_key": "discount-snapshot-pay",
    }, headers=headers)
    assert payment.status_code == 200
    receipt = client.get(f"/api/v1/pos/orders/{order_id}/receipt", headers=headers)
    assert receipt.status_code == 200
    receipt_line = receipt.json()["lines"][0]
    assert Decimal(receipt_line["original_unit_price"]) == Decimal("80.00")
    assert Decimal(receipt_line["final_unit_price"]) == Decimal("67.500000")
    assert Decimal(receipt_line["discount_amount"]) == Decimal("25.00")
    assert Decimal(receipt_line["line_total"]) == Decimal("135.00")
    assert line.original_unit_price == Decimal("80.00")


def test_discount_limit_requires_other_manager_approval(client: TestClient, db: Session, two_orgs_with_owners):
    org, cashier = two_orgs_with_owners[0]
    branch, product, tier, headers = _setup_pos(client, db, org, cashier)
    cashier.role = Role.CASHIER
    org.settings = {"discount_policy": {"role_max_percent": {
        "CASHIER": "5", "MANAGER": "15", "OWNER": "100",
    }}}
    manager = User(
        organization_id=org.id,
        email="discount-manager@example.com",
        full_name="Discount Manager",
        role=Role.MANAGER,
        password_hash=hash_password("ManagerPassword123!"),
    )
    db.add(manager)
    db.commit()

    checkout = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "discount-approval",
        "order_discount": {"type": "PERCENTAGE", "value": "10"},
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}],
    }, headers=headers)
    assert checkout.status_code == 200, checkout.text
    order_id = UUID(checkout.json()["order_id"])
    assert checkout.json()["status"] == "PENDING_APPROVAL"

    denied = client.post(f"/api/v1/pos/orders/{order_id}/approve-discount", json={
        "manager_email": manager.email,
        "manager_password": "wrong-password",
    }, headers=headers)
    assert denied.status_code == 403
    approved = client.post(f"/api/v1/pos/orders/{order_id}/approve-discount", json={
        "manager_email": manager.email,
        "manager_password": "ManagerPassword123!",
    }, headers=headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "PENDING_PAYMENT"
    assert approved.json()["discount_approved_by_user_id"] == str(manager.id)

    over_limit = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "discount-manager-limit",
        "order_discount": {"type": "PERCENTAGE", "value": "20"},
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}],
    }, headers=headers)
    assert over_limit.status_code == 200
    denied_by_limit = client.post(
        f"/api/v1/pos/orders/{over_limit.json()['order_id']}/approve-discount",
        json={"manager_email": manager.email, "manager_password": "ManagerPassword123!"},
        headers=headers,
    )
    assert denied_by_limit.status_code == 403