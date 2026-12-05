
"""Phase 1 tests — multi-channel session reconciliation."""

import pytest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from app.core.security import create_access_token
from app.models.branch import Branch
from app.models.order import Order
from app.models.enums import (
    OrderStatus,
    PaymentMethod,
    PaymentStatus,
    ReturnStatus,
)
from app.models.payment import Payment
from app.models.returns import Return
from app.services.session_finance import summarise_channel


# ---------------------------------------------------------------------------
# Test fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def org(db, two_orgs_with_owners):
    organization, _owner = two_orgs_with_owners[0]

    # Ensure operational access remains valid during these tests.
    organization.trial_ends_at = (
        datetime.now(timezone.utc) + timedelta(days=30)
    )
    db.commit()
    db.refresh(organization)

    return organization


@pytest.fixture
def owner(two_orgs_with_owners):
    _organization, user = two_orgs_with_owners[0]
    return user


@pytest.fixture
def branch(db, org):
    test_branch = Branch(
        organization_id=org.id,
        name="Test Branch",
        code="TEST",
        timezone="Africa/Nairobi",
        settings={},
    )
    db.add(test_branch)
    db.commit()
    db.refresh(test_branch)

    return test_branch


@pytest.fixture
def auth_headers(owner):
    token = create_access_token(
        subject=str(owner.id),
        extra={"tv": getattr(owner, "token_version", 0)},
    )
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mk_payment(
    db,
    org_id,
    branch_id,
    method,
    amount,
    change=Decimal("0"),
    detail=None,
    confirmed=True,
):
    payment = Payment(
        organization_id=org_id,
        branch_id=branch_id,
        method=method,
        status=(
            PaymentStatus.CONFIRMED
            if confirmed
            else PaymentStatus.INITIATED
        ),
        amount=amount,
        change_given=change,
        payment_method_detail=detail,
        idempotency_key=str(uuid4()),
        confirmed_at=(
            datetime.now(timezone.utc) if confirmed else None
        ),
        actor_user_id=None,
    )
    db.add(payment)
    return payment


def _mk_return(db, org_id, branch_id, method, amount):
    # A return must reference an existing order.
    order = Order(
        organization_id=org_id,
        branch_id=branch_id,
        status=OrderStatus.PAID,
        subtotal=amount,
        total=amount,
        payment_confirmed_at=datetime.now(timezone.utc),
    )
    db.add(order)
    db.flush()

    returned = Return(
        organization_id=org_id,
        branch_id=branch_id,
        order_id=order.id,
        return_number=f"R-{uuid4().hex[:6]}",
        reason="test",
        status=ReturnStatus.APPROVED,
        refund_method=method,
        refund_amount=amount,
    )
    db.add(returned)
    return returned


# ---------------------------------------------------------------------------
# Cash calculation
# ---------------------------------------------------------------------------

class TestCashCalculation:

    def test_cash_received_excludes_change(self, db, org, branch):
        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.CASH,
            amount=Decimal("1000"),
            change=Decimal("200"),
        )
        db.commit()

        summary = summarise_channel(
            db,
            organization_id=org.id,
            branch_id=branch.id,
            session_date=date.today(),
            method="CASH",
            detail_key="",
            opening_balance=Decimal("2000"),
        )

        assert summary["total_received"] == Decimal("800.00")
        assert summary["total_change_given"] == Decimal("200.00")
        assert summary["expected_balance"] == Decimal("2800.00")

    def test_mpesa_payment_not_counted_as_cash(self, db, org, branch):
        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.MPESA,
            amount=Decimal("5000"),
            detail="TILL",
        )
        db.commit()

        summary = summarise_channel(
            db,
            organization_id=org.id,
            branch_id=branch.id,
            session_date=date.today(),
            method="CASH",
            detail_key="",
            opening_balance=Decimal("1000"),
        )

        assert summary["total_received"] == Decimal("0.00")
        assert summary["expected_balance"] == Decimal("1000.00")

    def test_cash_refund_subtracted(self, db, org, branch):
        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.CASH,
            amount=Decimal("3000"),
        )

        _mk_return(
            db,
            org.id,
            branch.id,
            PaymentMethod.CASH,
            Decimal("500"),
        )
        db.commit()

        summary = summarise_channel(
            db,
            organization_id=org.id,
            branch_id=branch.id,
            session_date=date.today(),
            method="CASH",
            detail_key="",
            opening_balance=Decimal("2000"),
        )

        assert summary["total_refunds"] == Decimal("500.00")
        assert summary["expected_balance"] == Decimal("4500.00")


# ---------------------------------------------------------------------------
# M-Pesa channel isolation
# ---------------------------------------------------------------------------

class TestMpesaChannelIsolation:

    def test_till_and_pochi_are_separate(self, db, org, branch):
        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.MPESA,
            amount=Decimal("10000"),
            detail="TILL",
        )

        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.MPESA,
            amount=Decimal("4000"),
            detail="POCHI",
        )
        db.commit()

        till = summarise_channel(
            db,
            organization_id=org.id,
            branch_id=branch.id,
            session_date=date.today(),
            method="MPESA",
            detail_key="TILL",
            opening_balance=Decimal("5000"),
        )

        pochi = summarise_channel(
            db,
            organization_id=org.id,
            branch_id=branch.id,
            session_date=date.today(),
            method="MPESA",
            detail_key="POCHI",
            opening_balance=Decimal("3000"),
        )

        assert till["total_received"] == Decimal("10000.00")
        assert till["expected_balance"] == Decimal("15000.00")
        assert pochi["total_received"] == Decimal("4000.00")
        assert pochi["expected_balance"] == Decimal("7000.00")
        assert (
            till["total_received"] + pochi["total_received"]
            == Decimal("14000.00")
        )


# ---------------------------------------------------------------------------
# Multi-channel close endpoint
# ---------------------------------------------------------------------------

class TestCloseEndpointMultiChannel:

    def test_close_with_multi_channel_actuals(
        self, client, auth_headers, db, org, branch
    ):
        response = client.post(
            "/api/v1/daily-sessions/open",
            headers=auth_headers,
            json={
                "branch_id": str(branch.id),
                "channels": [
                    {
                        "method": "CASH",
                        "detail": None,
                        "opening_balance": 2000,
                    },
                    {
                        "method": "MPESA",
                        "detail": "TILL",
                        "opening_balance": 5000,
                    },
                ],
            },
        )

        assert response.status_code == 201, response.text
        session_id = response.json()["id"]

        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.CASH,
            amount=Decimal("3000"),
        )

        _mk_payment(
            db,
            org.id,
            branch.id,
            PaymentMethod.MPESA,
            amount=Decimal("8000"),
            detail="TILL",
        )
        db.commit()

        response = client.post(
            f"/api/v1/daily-sessions/{session_id}/close",
            headers=auth_headers,
            json={
                "closing_channels": [
                    {
                        "method": "CASH",
                        "detail": None,
                        "actual_balance": 4900,
                    },
                    {
                        "method": "MPESA",
                        "detail": "TILL",
                        "actual_balance": 13000,
                    },
                ],
            },
        )

        assert response.status_code == 200, response.text

        body = response.json()

        cash_channel = next(
            channel
            for channel in body["channels"]
            if channel["method"] == "CASH"
        )

        assert cash_channel["expected_balance"] == "5000.00"
        assert cash_channel["variance"] == "-100.00"

        till_channel = next(
            channel
            for channel in body["channels"]
            if channel["method"] == "MPESA"
            and channel["detail"] == "TILL"
        )

        assert till_channel["variance"] == "0.00"


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:

    def test_legacy_open_cash_only(self, client, auth_headers, branch):
        response = client.post(
            "/api/v1/daily-sessions/open",
            headers=auth_headers,
            json={
                "branch_id": str(branch.id),
                "opening_cash": 1500,
            },
        )

        assert response.status_code == 201, response.text
        assert len(response.json()["channels"]) == 1
        assert response.json()["channels"][0]["method"] == "CASH"

    def test_legacy_close_actual_cash_only(
        self, client, auth_headers, db, org, branch
    ):
        response = client.post(
            "/api/v1/daily-sessions/open",
            headers=auth_headers,
            json={
                "branch_id": str(branch.id),
                "opening_cash": 1000,
            },
        )

        assert response.status_code == 201, response.text
        session_id = response.json()["id"]

        response = client.post(
            f"/api/v1/daily-sessions/{session_id}/close",
            headers=auth_headers,
            json={"actual_cash": 1000},
        )

        assert response.status_code == 200, response.text
        assert response.json()["actual_cash"] == "1000.00"


# ---------------------------------------------------------------------------
# Zero opening balances
# ---------------------------------------------------------------------------

class TestZeroOpening:

    def test_open_with_zero_balances(self, client, auth_headers, branch):
        response = client.post(
            "/api/v1/daily-sessions/open",
            headers=auth_headers,
            json={
                "branch_id": str(branch.id),
                "open_with_zero_balances": True,
            },
        )

        assert response.status_code == 201, response.text
        assert response.json()["opening_cash"] == "0.00"


# ---------------------------------------------------------------------------
# Current session endpoint
# ---------------------------------------------------------------------------

class TestCurrentEndpoint:

    def test_current_returns_null_when_no_open_session(
        self, client, auth_headers, branch
    ):
        response = client.get(
            f"/api/v1/daily-sessions/current?branch_id={branch.id}",
            headers=auth_headers,
        )

        assert response.status_code == 200, response.text
        assert response.json() is None

    def test_current_returns_open_session(
        self, client, auth_headers, branch
    ):
        response = client.post(
            "/api/v1/daily-sessions/open",
            headers=auth_headers,
            json={
                "branch_id": str(branch.id),
                "opening_cash": 0,
            },
        )

        assert response.status_code == 201, response.text

        response = client.get(
            f"/api/v1/daily-sessions/current?branch_id={branch.id}",
            headers=auth_headers,
        )

        assert response.status_code == 200, response.text
        assert response.json() is not None
        assert response.json()["status"] == "OPEN"
