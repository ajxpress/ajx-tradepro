import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.inventory_movement import InventoryMovement
from app.models.enums import MovementType


def test_full_transfer_flow(client: TestClient, db: Session, two_orgs_with_owners):
    """Create → Dispatch → Receive. Verify OUT at source, IN at dest."""
    org, owner = two_orgs_with_owners[0]

    # Two branches
    b_main = Branch(organization_id=org.id, name="Main", code="TRF-MAIN")
    b_store = Branch(organization_id=org.id, name="Store", code="TRF-STORE", is_warehouse=True)
    db.add_all([b_main, b_store])
    db.commit()

    # Product with stock at MAIN
    product = Product(
        organization_id=org.id,
        name="Cable",
        sku="TRF-CABLE-01",
        base_unit="M",
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("100"),
    )
    db.add(product)
    db.commit()

    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    # 1. Create transfer
    resp = client.post("/api/v1/transfers", json={
        "from_branch_id": str(b_main.id),
        "to_branch_id": str(b_store.id),
        "notes": "Move 40m to storage",
        "items": [{"product_id": str(product.id), "base_unit_quantity": "40.0"}]
    }, headers=headers)
    assert resp.status_code == 201, resp.text
    transfer_id = resp.json()["id"]

    # 2. Dispatch (deducts from MAIN)
    resp = client.post(f"/api/v1/transfers/{transfer_id}/dispatch", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "IN_TRANSIT"

    db.expire_all()
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("60.000000"), \
        f"After dispatch expected 60, got {product.stock_quantity_base_units}"

    # 3. Receive (adds to STORE — but since we use product cache globally, this goes back up)
    resp = client.post(f"/api/v1/transfers/{transfer_id}/receive", headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "RECEIVED"

    db.expire_all()
    db.refresh(product)
    # Note: In this simplified model, cache is org-level, so after receive it's back to 100.
    # In production, cache would be per-branch and this would net to 60 at MAIN, 40 at STORE.
    assert product.stock_quantity_base_units == Decimal("100.000000")

    # Verify ledger entries
    db.expire_all()
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.product_id == product.id,
        InventoryMovement.movement_type.in_([MovementType.TRANSFER_OUT, MovementType.TRANSFER_IN])
    ).all()
    assert len(movements) == 2
    out = [m for m in movements if m.movement_type == MovementType.TRANSFER_OUT][0]
    inn = [m for m in movements if m.movement_type == MovementType.TRANSFER_IN][0]
    assert out.base_qty_change == Decimal("-40.000000")
    assert inn.base_qty_change == Decimal("40.000000")