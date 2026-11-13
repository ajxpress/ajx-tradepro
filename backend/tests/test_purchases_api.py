import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.enums import MovementType
from app.models.inventory_movement import InventoryMovement


def test_full_grn_flow(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Test the full Purchase Order lifecycle:
    1. Create supplier + branch + product (setup)
    2. Create PO (DRAFT)
    3. Receive PO (should trigger StockService + Weighted Average)
    4. Verify product cache, ledger, and average cost
    """
    org, owner = two_orgs_with_owners[0]
    
    # --- SETUP ---
    branch = Branch(organization_id=org.id, name="Main", code="MAIN")
    db.add(branch)
    db.commit()
    
    # Create a product: 100m Roll, cost 8000 per roll (80/m)
    product = Product(
        organization_id=org.id,
        name="Test Cable",
        sku="PUR-TEST-01",
        base_unit="M",
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("0"),
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    db.refresh(branch)

    # Log in
    response = client.post("/api/v1/auth/login", json={
        "email": owner.email,
        "password": "Password123!"
    })
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # --- 1. Create supplier ---
    supplier_payload = {"name": "Test Supplier"}
    resp = client.post("/api/v1/suppliers", json=supplier_payload, headers=headers)
    assert resp.status_code == 201, resp.text
    supplier_id = resp.json()["id"]

    # --- 2. Create Purchase Order (DRAFT) ---
    # Buying 5 rolls = 500m. Cost per roll = 10,000 (so 100/m)
    purchase_payload = {
        "supplier_id": supplier_id,
        "branch_id": str(branch.id),
        "purchase_date": "2025-01-15",
        "items": [
            {
                "product_id": str(product.id),
                "buying_unit_name": "Roll",
                "units_per_buying_unit": "100.0",
                "quantity_buying_units": "5.0",
                "unit_cost_per_buying_unit": "10000.00"
            }
        ]
    }
    resp = client.post("/api/v1/purchases", json=purchase_payload, headers=headers)
    assert resp.status_code == 201, resp.text
    purchase_data = resp.json()
    assert purchase_data["status"] == "DRAFT"
    purchase_id = purchase_data["id"]

    # --- 3. Receive the Purchase Order ---
    resp = client.post(f"/api/v1/purchases/{purchase_id}/receive", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "RECEIVED"

    # --- 4. VERIFY EVERYTHING ---
    db.expire_all()
    
    # A. Verify product stock cache (should be 500m)
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("500.000000"), \
        f"Expected 500m, got {product.stock_quantity_base_units}"
    
    # B. Verify weighted average cost updated.
    # Old: 0 stock @ 0 cost. New: 500m @ 100/m.
    # The product.buying_cost_per_unit should now be 10,000 (100 * 100)
    assert product.buying_cost_per_unit == Decimal("10000.00"), \
        f"Expected new cost 10,000, got {product.buying_cost_per_unit}"

    # C. Verify ledger entry
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.product_id == product.id
    ).all()
    assert len(movements) == 1
    assert movements[0].movement_type == MovementType.GRN
    assert movements[0].base_qty_change == Decimal("500.000000")
    assert movements[0].cost_per_base_unit_at_event == Decimal("100.000000")


def test_double_receive_blocked(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Test that a Purchase can't be received twice (prevents double stock addition).
    """
    org, owner = two_orgs_with_owners[0]
    
    branch = Branch(organization_id=org.id, name="Main", code="MAIN")
    db.add(branch)
    db.commit()

    product = Product(
        organization_id=org.id, name="Test", sku="DUP-RX-01",
        base_unit="PCS", units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("100"),
    )
    db.add(product)
    db.commit()

    response = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    resp = client.post("/api/v1/suppliers", json={"name": "S1"}, headers=headers)
    supplier_id = resp.json()["id"]

    resp = client.post("/api/v1/purchases", json={
        "supplier_id": supplier_id,
        "branch_id": str(branch.id),
        "purchase_date": "2025-01-15",
        "items": [{
            "product_id": str(product.id),
            "units_per_buying_unit": "1.0",
            "quantity_buying_units": "10.0",
            "unit_cost_per_buying_unit": "100.00"
        }]
    }, headers=headers)
    purchase_id = resp.json()["id"]

    # First receive succeeds
    resp = client.post(f"/api/v1/purchases/{purchase_id}/receive", headers=headers)
    assert resp.status_code == 200

    # Second receive should fail
    resp = client.post(f"/api/v1/purchases/{purchase_id}/receive", headers=headers)
    assert resp.status_code == 400
    assert "already" in resp.json()["detail"].lower()