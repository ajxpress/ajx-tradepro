import pytest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.organization import Organization
from app.models.subscription_invoice import SubscriptionInvoice


def _login(client, owner):
    resp = client.post("/api/v1/auth/login", json={
        "email": owner.email, "password": "Password123!"
    })
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_subscription_status_fresh_org(client: TestClient, db: Session, two_orgs_with_owners):
    """A fresh org with no invoice should show unlocked, days=0 or None."""
    org, owner = two_orgs_with_owners[0]
    headers = _login(client, owner)

    resp = client.get("/api/v1/subscription/status", headers=headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["is_locked"] is False
    assert data["unpaid_invoice_id"] is None
    assert data["unpaid_amount"] is None


def test_generate_invoice_idempotent(client: TestClient, db: Session, two_orgs_with_owners):
    """Generating twice returns the same invoice (same number)."""
    org, owner = two_orgs_with_owners[0]
    headers = _login(client, owner)

    resp1 = client.post("/api/v1/subscription/invoices/generate", headers=headers)
    assert resp1.status_code == 201, resp1.text
    inv1 = resp1.json()

    resp2 = client.post("/api/v1/subscription/invoices/generate", headers=headers)
    assert resp2.status_code == 201, resp2.text
    inv2 = resp2.json()

    assert inv1["id"] == inv2["id"]
    assert inv1["invoice_number"] == inv2["invoice_number"]
    assert Decimal(inv1["amount"]) == Decimal("5000.00")
    assert inv1["status"] == "PENDING"


def test_lockout_when_grace_expired(client: TestClient, db: Session, two_orgs_with_owners):
    """
    Simulate: pending invoice + expired grace period.
    Any non-billing endpoint should return 402.
    """
    org, owner = two_orgs_with_owners[0]
    headers = _login(client, owner)

    # Create a pending invoice
    resp = client.post("/api/v1/subscription/invoices/generate", headers=headers)
    assert resp.status_code == 201
    invoice_id = resp.json()["id"]

    # Force grace period into the past
    db.expire_all()
    org = db.get(Organization, org.id)
    org.grace_period_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()

    # Now hit a non-billing endpoint — should get 402
    resp = client.get("/api/v1/products", headers=headers)
    assert resp.status_code == 402, f"Expected 402, got {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body["error"] == "subscription_expired"
    assert body["unpaid_invoice_id"] == invoice_id
    assert Decimal(body["unpaid_amount"]) == Decimal("5000.00")

    # Billing endpoint should STILL work
    resp = client.get("/api/v1/subscription/status", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["is_locked"] is True


def test_payment_unlocks(client: TestClient, db: Session, two_orgs_with_owners):
    """After paying the unpaid invoice, the org should unlock."""
    org, owner = two_orgs_with_owners[0]
    headers = _login(client, owner)

    # Create invoice + force lockout
    resp = client.post("/api/v1/subscription/invoices/generate", headers=headers)
    invoice_id = resp.json()["id"]

    db.expire_all()
    org = db.get(Organization, org.id)
    org.grace_period_ends_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()

    # Confirm lockout
    resp = client.get("/api/v1/products", headers=headers)
    assert resp.status_code == 402

    # Pay the invoice
    resp = client.post(f"/api/v1/subscription/pay/{invoice_id}", json={
        "phone_number": "254712345678",
        "idempotency_key": "sub-pay-test-001"
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "PAID"

    # Verify grace period cleared and unlocked
    db.expire_all()
    resp = client.get("/api/v1/products", headers=headers)
    assert resp.status_code == 200, f"Should be unlocked, got {resp.status_code}: {resp.text}"


def test_pay_already_paid_is_idempotent(client: TestClient, db: Session, two_orgs_with_owners):
    """Paying an already-paid invoice should return PAID without error."""
    org, owner = two_orgs_with_owners[0]
    headers = _login(client, owner)

    resp = client.post("/api/v1/subscription/invoices/generate", headers=headers)
    invoice_id = resp.json()["id"]

    # First payment
    resp1 = client.post(f"/api/v1/subscription/pay/{invoice_id}", json={
        "phone_number": "254712345678",
        "idempotency_key": "sub-pay-idem-001"
    }, headers=headers)
    assert resp1.status_code == 200
    assert resp1.json()["status"] == "PAID"

    # Second payment — same response, no new charge
    resp2 = client.post(f"/api/v1/subscription/pay/{invoice_id}", json={
        "phone_number": "254712345678",
        "idempotency_key": "sub-pay-idem-001"
    }, headers=headers)
    assert resp2.status_code == 200
    assert resp2.json()["status"] == "PAID"
    assert resp2.json()["invoice_id"] == invoice_id