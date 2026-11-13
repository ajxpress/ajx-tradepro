import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.enums import UnitOfMeasure, MovementType
from app.models.product import Product
from app.models.branch import Branch
from app.models.inventory_movement import InventoryMovement


def test_create_product_with_opening_stock(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    
    # Create a branch first
    branch = Branch(organization_id=org.id, name="Main", code="MAIN")
    db.add(branch)
    db.commit() # Make sure it's saved to the DB
    db.refresh(branch)

    # Log in
    response = client.post("/api/v1/auth/login", json={
        "email": owner.email,
        "password": "Password123!"
    })
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "name": "Test API Cable",
        "sku": "CABLE-API-TEST",
        "base_unit": "M",
        "buying_unit_name": "Roll",
        "units_per_buying_unit": "100.0",
        "buying_cost_per_unit": "8000.00",
        "tax_rate": "0.16",
        "opening_stock_quantity": "50.0",
        "opening_stock_branch_id": str(branch.id),
        "price_tiers": [
            {
                "tier_name": "Meter",
                "base_unit_quantity": "1.0",
                "price": "80.00",
                "is_default": True
            }
        ]
    }

    # NOTE: No trailing slash here
    resp = client.post("/api/v1/products", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    product_data = resp.json()
    
    assert product_data["stock_quantity_base_units"] == "50.000000"
    assert len(product_data["price_tiers"]) == 1

    product_id = product_data["id"]
    
    # Refresh the db session to see what the API did
    db.expire_all()
    
    movements = db.query(InventoryMovement).filter(InventoryMovement.product_id == product_id).all()
    assert len(movements) == 1
    assert movements[0].movement_type == MovementType.OPENING_STOCK
    assert movements[0].base_qty_change == Decimal("50.000000")


def test_duplicate_sku_fails(client: TestClient, db: Session, two_orgs_with_owners):
    org, owner = two_orgs_with_owners[0]
    
    response = client.post("/api/v1/auth/login", json={
        "email": owner.email,
        "password": "Password123!"
    })
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    payload = {
        "name": "Product A",
        "sku": "DUPE-SKU",
        "base_unit": "PCS",
        "units_per_buying_unit": "1.0",
        "buying_cost_per_unit": "10.00"
    }

    # NOTE: No trailing slash here
    resp1 = client.post("/api/v1/products", json=payload, headers=headers)
    assert resp1.status_code == 201

    resp2 = client.post("/api/v1/products", json=payload, headers=headers)
    assert resp2.status_code == 400
    assert "SKU already exists" in resp2.json()["detail"]