import pytest
from decimal import Decimal
from datetime import date, timedelta
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.wastage import WastageLog
from app.models.enums import WastageReason


def _seed_transactions(client, db, org, owner):
    """
    Creates a controlled dataset for report verification:
    - Product: Cable, cost 80/m, sell 100/m, tax 0
    - Sells 10m -> revenue 1000, cogs 800, profit 200
    - Sells 5m  -> revenue 500,  cogs 400, profit 100
    - Wastage: 3m * 80 = 240 loss
    """
    branch = Branch(organization_id=org.id, name="Main", code="RPT-MAIN")
    db.add(branch)
    db.commit()
    db.refresh(branch)

    product = Product(
        organization_id=org.id,
        name="Report Cable",
        sku="RPT-CABLE-01",
        base_unit="M",
        buying_unit_name="Roll",
        units_per_buying_unit=Decimal("100"),
        buying_cost_per_unit=Decimal("8000.00"),
        stock_quantity_base_units=Decimal("100"),
        tax_rate=Decimal("0"),
    )
    db.add(product)
    db.commit()

    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=product.id,
        tier_name="Meter",
        base_unit_quantity=Decimal("1.0"),
        price=Decimal("100.00"),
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

    # Sale 1: 10m
    resp = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "rpt-1",
        "discount_total": "0",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "10.0"}]
    }, headers=headers)
    order1 = resp.json()["order_id"]
    client.post(f"/api/v1/pos/orders/{order1}/pay", json={
        "method": "CASH", "amount": "1000.00", "idempotency_key": "rpt-idem-1"
    }, headers=headers)

    # Sale 2: 5m
    resp = client.post("/api/v1/pos/checkout", json={
        "cart_session_id": "rpt-2",
        "discount_total": "0",
        "items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "5.0"}]
    }, headers=headers)
    order2 = resp.json()["order_id"]
    client.post(f"/api/v1/pos/orders/{order2}/pay", json={
        "method": "CASH", "amount": "500.00", "idempotency_key": "rpt-idem-2"
    }, headers=headers)

    # Wastage: 3m @ 80 = 240
    from app.services.stock import StockService
    from app.models.enums import MovementType
    StockService._record_movement(
        db=db, organization_id=org.id, branch_id=branch.id,
        product=product, movement_type=MovementType.WASTAGE,
        qty_change=Decimal("-3"), cost_per_base_unit=Decimal("80"),
        actor_user_id=owner.id,
    )
    wastage = WastageLog(
        organization_id=org.id,
        branch_id=branch.id,
        product_id=product.id,
        base_unit_quantity=Decimal("3"),
        cost_per_base_unit_snapshot=Decimal("80"),
        financial_loss=Decimal("240.00"),
        reason_category=WastageReason.DAMAGED,
        approval_status="APPROVED",
    )
    db.add(wastage)
    db.commit()

    return branch, product, headers


def test_profit_and_loss_matches_manual(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Verify P&L report matches manual calculation:
    Revenue: 1500 (1000+500)
    COGS:    1200 (800+400)
    Gross:   300
    Wastage: 240
    Net:     60
    """
    org, owner = two_orgs_with_owners[0]
    branch, product, headers = _seed_transactions(client, db, org, owner)

    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    resp = client.get(
        f"/api/v1/reports/profit-and-loss?from_date={yesterday}&to_date={tomorrow}",
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    pl = resp.json()

    assert Decimal(pl["revenue"]) == Decimal("1500.00")
    assert Decimal(pl["cogs"]) == Decimal("1200.00")
    assert Decimal(pl["gross_profit"]) == Decimal("300.00")
    assert Decimal(pl["wastage_loss"]) == Decimal("240.00")
    assert Decimal(pl["net_expenses"]) == Decimal("240.00")
    assert Decimal(pl["net_profit"]) == Decimal("60.00")


def test_sales_summary(client: TestClient, db: Session, two_orgs_with_owners):
    """sales-summary should aggregate correctly."""
    org, owner = two_orgs_with_owners[0]
    branch, product, headers = _seed_transactions(client, db, org, owner)

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    resp = client.get(
        f"/api/v1/reports/sales-summary?from_date={yesterday}&to_date={tomorrow}",
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_orders"] == 2
    assert Decimal(data["total_sales"]) == Decimal("1500.00")
    assert Decimal(data["total_cogs"]) == Decimal("1200.00")
    assert Decimal(data["gross_profit"]) == Decimal("300.00")
    # Avg order = 1500/2 = 750
    assert Decimal(data["average_order_value"]) == Decimal("750.00")


def test_profit_per_product(client: TestClient, db: Session, two_orgs_with_owners):
    """profit-per-product should show 1 product with 300 profit."""
    org, owner = two_orgs_with_owners[0]
    branch, product, headers = _seed_transactions(client, db, org, owner)

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    resp = client.get(
        f"/api/v1/reports/profit-per-product?from_date={yesterday}&to_date={tomorrow}",
        headers=headers,
    )
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["product_name"] == "Report Cable"
    assert Decimal(rows[0]["total_revenue"]) == Decimal("1500.00")
    assert Decimal(rows[0]["gross_profit"]) == Decimal("300.00")
    # 300/1500 = 20%
    assert Decimal(rows[0]["margin_pct"]) == Decimal("20.00")


def test_low_stock(client: TestClient, db: Session, two_orgs_with_owners):
    """Product at reorder_level should appear in low-stock report."""
    org, owner = two_orgs_with_owners[0]
    
    branch = Branch(organization_id=org.id, name="LSC", code="LSC-MAIN")
    db.add(branch)
    db.commit()

    low_product = Product(
        organization_id=org.id,
        name="Low Stock Item",
        sku="LOW-001",
        base_unit="PCS",
        units_per_buying_unit=Decimal("1"),
        buying_cost_per_unit=Decimal("10"),
        stock_quantity_base_units=Decimal("2"),
        reorder_level=Decimal("5"),
    )
    db.add(low_product)
    db.commit()

    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    resp = client.get("/api/v1/reports/low-stock", headers=headers)
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["product_name"] == "Low Stock Item"
    assert Decimal(rows[0]["shortfall"]) == Decimal("3.000000")