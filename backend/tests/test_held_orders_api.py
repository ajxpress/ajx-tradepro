"""Held-order API regression tests.

These tests exercise the /pos/held router end-to-end. They use the `db`
and `client` fixtures from conftest.py and manually build a branch, product,
and tier to test the held-order lifecycle.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

# The conftest already guards TEST_DATABASE_URL and DATABASE_URL equality.
# We can just import the models.
from app.models.branch import Branch
from app.models.enums import MovementType, OrderStatus, SerialStatus, Role
from app.models.inventory_movement import InventoryMovement
from app.models.order import Order
from app.models.organization import Organization
from app.models.product import Product
from app.models.product_price_tier import ProductPriceTier
from app.models.serial_number import SerialNumber
from app.models.user import User


@pytest.fixture()
def pos_context(db: Session, client: TestClient):
    """Sets up a branch, a cashier, a product, and authenticates the client."""
    # 1. Create Organization
    org = Organization(
        name="Test Org",
        slug=f"test-org-{uuid.uuid4().hex[:6]}",
        business_type="WHOLESALE_RETAIL",
    )
    db.add(org)
    db.flush()

    # 2. Create Branch
    branch = Branch(
        organization_id=org.id,
        name="Main Branch",
        code=f"BR-{uuid.uuid4().hex[:4]}",
    )
    db.add(branch)
    db.flush()

    # 3. Create Cashier
    from app.core.security import hash_password
    cashier = User(
        organization_id=org.id,
        branch_id=branch.id,
        email=f"cashier-{uuid.uuid4().hex[:6]}@test.com",
        full_name="Test Cashier",
        role=Role.CASHIER,
        password_hash=hash_password("Password123!"),
        is_active=True,
    )
    db.add(cashier)
    db.flush()

    # 4. Create Product & Tier
    product = Product(
        organization_id=org.id,
        name="Test Widget",
        sku=f"WID-{uuid.uuid4().hex[:4]}",
        base_unit="PCS",
        stock_quantity_base_units=Decimal("100.00"),
        is_serialized=False,
    )
    db.add(product)
    db.flush()

    tier = ProductPriceTier(
        organization_id=org.id,
        product_id=product.id,
        tier_name="Retail",
        price=Decimal("10.00"),
        wholesale_price=Decimal("8.00"),
        base_unit_quantity=Decimal("1.00"),
        is_active=True,
    )
    db.add(tier)
    db.commit()

    # 5. Authenticate
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": cashier.email, "password": "Password123!"}
    )
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    return {
        "client": client,
        "db": db,
        "headers": headers,
        "product": product,
        "tier": tier,
        "org": org,
        "cashier": cashier,
    }


def _hold_payload(product_id, tier_id, qty="2", cart="cart-held-1", **extra):
    body = {
        "cart_session_id": cart,
        "price_type": "RETAIL",
        "items": [
            {
                "product_id": str(product_id),
                "tier_id": str(tier_id),
                "quantity": qty,
            }
        ],
    }
    body.update(extra)
    return body


# ---------------------------------------------------------------------------
# Save / list / get
# ---------------------------------------------------------------------------
def test_save_held_order_does_not_deduct_stock(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    stock_before = Decimal(str(product.stock_quantity_base_units))

    r = c.post(
        "/api/v1/pos/held",
        json=_hold_payload(product.id, tier.id, qty="2"),
        headers=headers,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["lines"][0]["quantity"] == "2.000000"
    assert body["lines"][0]["tier_name"] == "Retail"
    assert body["lines"][0]["price_type"] == "RETAIL"

    db.expire_all()
    product_after = db.get(Product, product.id)
    assert Decimal(str(product_after.stock_quantity_base_units)) == stock_before

    # No SALE movement must exist for this draft's order_id
    order_id = uuid.UUID(body["order_id"])
    sale_moves = db.execute(
        select(InventoryMovement).where(
            InventoryMovement.movement_type == MovementType.SALE,
            InventoryMovement.reference_id == order_id,
        )
    ).scalars().all()
    assert sale_moves == []


def test_save_held_order_is_idempotent_for_same_cart(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r1 = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="dup"), headers=headers)
    assert r1.status_code == 201
    id1 = r1.json()["order_id"]

    r2 = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "3", cart="dup"), headers=headers)
    assert r2.status_code == 201
    id2 = r2.json()["order_id"]

    assert id1 == id2
    assert r2.json()["lines"][0]["quantity"] == "3.000000"

    drafts = db.execute(
        select(Order).where(
            Order.status == OrderStatus.DRAFT,
            Order.cart_session_id == "dup",
        )
    ).scalars().all()
    assert len(drafts) == 1


def test_list_held_orders_only_shows_own_drafts(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="a"), headers=headers)
    c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "2", cart="b"), headers=headers)

    r = c.get("/api/v1/pos/held", headers=headers)
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 2
    me = pos_context["cashier"]
    for item in items:
        o = db.get(Order, uuid.UUID(item["order_id"]))
        assert o.cashier_id == me.id
        assert o.status == OrderStatus.DRAFT


def test_get_held_order_returns_full_snapshot(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post(
        "/api/v1/pos/held",
        json=_hold_payload(product.id, tier.id, "2", cart="snap", note="waiting for manager"),
        headers=headers,
    )
    oid = r.json()["order_id"]

    r2 = c.get(f"/api/v1/pos/held/{oid}", headers=headers)
    assert r2.status_code == 200
    got = r2.json()
    assert got["note"] == "waiting for manager"
    assert got["price_type"] == "RETAIL"
    assert got["lines"][0]["tier_name"] == "Retail"
    assert got["lines"][0]["original_unit_price"] == r.json()["lines"][0]["original_unit_price"]


# ---------------------------------------------------------------------------
# Patch
# ---------------------------------------------------------------------------
def test_patch_quantity_and_price_type_reprice(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="p1"), headers=headers)
    oid = r.json()["order_id"]
    retail_total = Decimal(r.json()["total"])

    r2 = c.patch(
        f"/api/v1/pos/held/{oid}",
        json={
            "price_type": "WHOLESALE",
            "items": [
                {"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "5"}
            ],
        },
        headers=headers,
    )
    assert r2.status_code == 200, r2.text
    body = r2.json()
    assert body["price_type"] == "WHOLESALE"
    assert body["lines"][0]["quantity"] == "5.000000"
    assert Decimal(body["total"]) != retail_total


def test_patch_can_clear_and_rebuild_items(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "3", cart="r1"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.patch(
        f"/api/v1/pos/held/{oid}",
        json={"items": [{"product_id": str(product.id), "tier_id": str(tier.id), "quantity": "1"}]},
        headers=headers,
    )
    assert r2.status_code == 200
    assert r2.json()["lines"][0]["quantity"] == "1.000000"


def test_patch_rejects_invalid_tier(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="bad"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.patch(
        f"/api/v1/pos/held/{oid}",
        json={"items": [{"product_id": str(product.id), "tier_id": str(uuid.uuid4()), "quantity": "1"}]},
        headers=headers,
    )
    assert r2.status_code == 400


# ---------------------------------------------------------------------------
# Discard
# ---------------------------------------------------------------------------
def test_discard_cancels_and_hides(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="d1"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.delete(f"/api/v1/pos/held/{oid}", headers=headers)
    assert r2.status_code == 204
    assert r2.content == b""

    db.expire_all()
    o = db.get(Order, uuid.UUID(oid))
    assert o.status == OrderStatus.CANCELLED
    assert o.cancelled_reason == "Held order discarded"

    r3 = c.get(f"/api/v1/pos/held/{oid}", headers=headers)
    assert r3.status_code == 404


# ---------------------------------------------------------------------------
# Resume
# ---------------------------------------------------------------------------
def test_resume_does_not_change_status(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "2", cart="res"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.post(f"/api/v1/pos/held/{oid}/resume", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["order_id"] == oid

    db.expire_all()
    o = db.get(Order, uuid.UUID(oid))
    assert o.status == OrderStatus.DRAFT


# ---------------------------------------------------------------------------
# Authorization / tenant isolation
# ---------------------------------------------------------------------------
def test_other_cashier_cannot_read_or_mutate(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="priv"), headers=headers)
    oid = r.json()["order_id"]

    from app.core.security import create_access_token, hash_password
    other = User(
        organization_id=pos_context["org"].id,
        branch_id=pos_context["cashier"].branch_id,
        email=f"other-{uuid.uuid4().hex[:6]}@test.local",
        full_name="Other Cashier",
        role=Role.CASHIER,
        is_active=True,
        password_hash=hash_password("Password123!"),
    )
    db.add(other)
    db.commit()

    other_headers = {"Authorization": f"Bearer {create_access_token(str(other.id))}"}

    r_get = c.get(f"/api/v1/pos/held/{oid}", headers=other_headers)
    assert r_get.status_code == 404

    r_patch = c.patch(
        f"/api/v1/pos/held/{oid}",
        json={"note": "tamper"},
        headers=other_headers,
    )
    assert r_patch.status_code == 404

    r_del = c.delete(f"/api/v1/pos/held/{oid}", headers=other_headers)
    assert r_del.status_code == 404

    assert c.get(f"/api/v1/pos/held/{oid}", headers=headers).status_code == 200


# ---------------------------------------------------------------------------
# Held order is not a sale
# ---------------------------------------------------------------------------
def test_held_order_has_no_receipt(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="nr"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.get(f"/api/v1/pos/orders/{oid}/receipt", headers=headers)
    assert r2.status_code == 400


def test_held_order_cannot_be_paid_directly(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="np"), headers=headers)
    oid = r.json()["order_id"]

    r2 = c.post(
        f"/api/v1/pos/orders/{oid}/pay",
        json={
            "method": "CASH",
            "amount": "100.00",
            "idempotency_key": str(uuid.uuid4()),
        },
        headers=headers,
    )
    assert r2.status_code == 400


# ---------------------------------------------------------------------------
# Expiry
# ---------------------------------------------------------------------------
def test_expired_hold_is_cancelled_on_next_list(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )
    r = c.post("/api/v1/pos/held", json=_hold_payload(product.id, tier.id, "1", cart="exp"), headers=headers)
    oid = uuid.UUID(r.json()["order_id"])

    # Force expiry in the DB — no sleeps.
    db.execute(
        Order.__table__.update()
        .where(Order.id == oid)
        .values(hold_expires_at=datetime.now(timezone.utc) - timedelta(minutes=5))
    )
    db.commit()

    r2 = c.get("/api/v1/pos/held", headers=headers)
    assert r2.status_code == 200
    assert all(uuid.UUID(i["order_id"]) != oid for i in r2.json())

    db.expire_all()
    o = db.get(Order, oid)
    assert o.status == OrderStatus.CANCELLED
    assert o.cancelled_reason == "Held order expired"


# ---------------------------------------------------------------------------
# Serial handling
# ---------------------------------------------------------------------------
def test_serial_reserves_on_hold_and_releases_on_discard(pos_context):
    c, db, headers, product, tier = (
        pos_context["client"], pos_context["db"], pos_context["headers"], 
        pos_context["product"], pos_context["tier"]
    )

    # Change product to serialized
    product.is_serialized = True
    serial = SerialNumber(
        organization_id=pos_context["org"].id,
        branch_id=product.branch_id if getattr(product, "branch_id", None) else pos_context["cashier"].branch_id,
        product_id=product.id,
        serial_number=f"SN-{uuid.uuid4().hex[:6]}",
        status=SerialStatus.IN_STOCK,
        cost_price=Decimal("5.00"),
    )
    db.add(serial)
    db.commit()

    r = c.post(
        "/api/v1/pos/held",
        json=_hold_payload(product.id, tier.id, "1", cart="ser",
                            items=[{
                                "product_id": str(product.id),
                                "tier_id": str(tier.id),
                                "quantity": "1",
                                "serial_number": serial.serial_number,
                            }]),
        headers=headers,
    )
    assert r.status_code == 201, r.text
    oid = r.json()["order_id"]

    db.expire_all()
    assert db.get(SerialNumber, serial.id).status == SerialStatus.RESERVED

    assert c.delete(f"/api/v1/pos/held/{oid}", headers=headers).status_code == 204

    db.expire_all()
    assert db.get(SerialNumber, serial.id).status == SerialStatus.IN_STOCK