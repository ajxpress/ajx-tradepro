import pytest
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.inventory_movement import InventoryMovement
from app.models.wastage import WastageLog
from app.models.enums import (
    MovementType,
    WastageReason,
    RestockAction,
)


def _setup_paid_order(client, db, org, owner):
    """Helper: creates branch, product, tier, fires a sale, returns headers + IDs."""
    branch = Branch(organization_id=org.id, name="Main", code="MAIN-RET")
    db.add(branch)
    db.commit()
    db.refresh(branch)

    product = Product(
        organization_id=org.id,
        name="Test Cable",
        sku="RET-CABLE-01",
        base_unit="M",
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("100"),
        tax_rate=Decimal("0"),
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
    db.refresh(owner)
    owner.branch_id = branch.id
    db.commit()

    # Fire a POS sale of 20m for 1600
    resp = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "ret-sess-001",
        "discount_total": "0",
        "items": [{
            "product_id": str(product.id),
            "tier_id": str(tier.id),
            "quantity": "20.0"
        }]
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    order_id = resp.json()["order_id"]

    resp = client.post(f"/api/v1/pos/orders/{order_id}/pay", json={
        "method": "CASH",
        "amount": "1600.00",
        "idempotency_key": "ret-idem-001"
    }, headers=headers)
    assert resp.status_code == 200, resp.text

    db.expire_all()
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("80.000000"), "Setup failed: stock should be 80"

    # Get the sale_item_id
    from app.models.order import SaleItem
    sale_item = db.query(SaleItem).filter(SaleItem.order_id == order_id).first()

    return branch, product, tier, order_id, sale_item, headers


def test_return_restock(client: TestClient, db: Session, two_orgs_with_owners):
    """Return 5m → RESTOCK → stock goes back from 80 to 85."""
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, order_id, sale_item, headers = _setup_paid_order(client, db, org, owner)

    payload = {
        "order_id": str(order_id),
        "reason": "Wrong size",
        "refund_method": "CASH",
        "items": [{
            "sale_item_id": str(sale_item.id),
            "quantity_returned": "5.0",
            "restock_action": "RESTOCK"
        }]
    }
    resp = client.post("/api/v1/returns", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return_data = resp.json()

    assert return_data["status"] == "COMPLETED"
    assert Decimal(return_data["refund_amount"]) == Decimal("400.00")  # 5 * 80

    # Verify stock is back up
    db.expire_all()
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("85.000000"), \
        f"Expected 85, got {product.stock_quantity_base_units}"

    # Verify RETURN_IN movement exists
    movements = db.query(InventoryMovement).filter(
        InventoryMovement.product_id == product.id,
        InventoryMovement.movement_type == MovementType.RETURN_IN
    ).all()
    assert len(movements) == 1
    assert movements[0].base_qty_change == Decimal("5.000000")


def test_return_write_off(client: TestClient, db: Session, two_orgs_with_owners):
    """Return 3m damaged → WRITE_OFF → creates WastageLog, stock stays at 80."""
    org, owner = two_orgs_with_owners[0]
    branch, product, tier, order_id, sale_item, headers = _setup_paid_order(client, db, org, owner)

    payload = {
        "order_id": str(order_id),
        "reason": "Damaged in transit",
        "refund_method": "CASH",
        "items": [{
            "sale_item_id": str(sale_item.id),
            "quantity_returned": "3.0",
            "restock_action": "WRITE_OFF"
        }]
    }
    resp = client.post("/api/v1/returns", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text

    # Stock should stay at 80 (write-off does NOT increase it)
    db.expire_all()
    db.refresh(product)
    assert product.stock_quantity_base_units == Decimal("80.000000"), \
        f"Expected 80, got {product.stock_quantity_base_units}"

    # Verify a WastageLog was created
    wastages = db.query(WastageLog).filter(
        WastageLog.organization_id == org.id,
        WastageLog.product_id == product.id
    ).all()
    assert len(wastages) == 1
    assert wastages[0].base_unit_quantity == Decimal("3.000000")
    assert wastages[0].reason_category == WastageReason.DAMAGED
    assert wastages[0].financial_loss == Decimal("240.00")  # 3 * 80 (cost)