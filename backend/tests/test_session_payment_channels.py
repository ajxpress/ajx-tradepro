"""Phase 1 tests — multi-channel session reconciliation."""
import pytest
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.models.daily_session import DailySession
from app.models.enums import PaymentMethod, PaymentStatus, ReturnStatus
from app.models.payment import Payment
from app.models.returns import Return
from app.models.session_payment_channel import SessionPaymentChannel
from app.services.session_finance import summarise_channel


def _mk_payment(db, org_id, branch_id, method, amount, change=Decimal("0"),
                detail=None, confirmed=True):
    p = Payment(
        organization_id=org_id,
        branch_id=branch_id,
        method=method,
        status=PaymentStatus.CONFIRMED if confirmed else PaymentStatus.INITIATED,
        amount=amount,
        change_given=change,
        payment_method_detail=detail,
        idempotency_key=str(uuid4()),
        confirmed_at=datetime.now(timezone.utc) if confirmed else None,
        actor_user_id=None,
    )
    db.add(p)
    return p


def _mk_return(db, org_id, branch_id, method, amount):
    r = Return(
        organization_id=org_id,
        branch_id=branch_id,
        order_id=uuid4(),
        return_number=f"R-{uuid4().hex[:6]}",
        reason="test",
        status=ReturnStatus.APPROVED,
        refund_method=method,
        refund_amount=amount,
    )
    db.add(r)
    return r


# ---------------------------------------------------------------------------
# Pure calculation tests (no DB) can mock summarise_channel later.
# The following tests exercise the real algorithm against a live DB.
# ---------------------------------------------------------------------------
class TestCashCalculation:
    def test_cash_received_excludes_change(self, db, org, branch):
        _mk_payment(db, org.id, branch.id, PaymentMethod.CASH,
                    amount=Decimal("1000"), change=Decimal("200"))
        db.commit()
        s = summarise_channel(
            db, organization_id=org.id, branch_id=branch.id,
            session_date=date.today(), method="CASH", detail_key="",
            opening_balance=Decimal("2000"),
        )
        # 1000 - 200 change = 800 received
        assert s["total_received"] == Decimal("800.00")
        assert s["total_change_given"] == Decimal("200.00")
        assert s["expected_balance"] == Decimal("2800.00")  # 2000 + 800

    def test_mpesa_payment_not_counted_as_cash(self, db, org, branch):
        _mk_payment(db, org.id, branch.id, PaymentMethod.MPESA,
                    amount=Decimal("5000"), detail="TILL")
        db.commit()
        s = summarise_channel(
            db, organization_id=org.id, branch_id=branch.id,
            session_date=date.today(), method="CASH", detail_key="",
            opening_balance=Decimal("1000"),
        )
        assert s["total_received"] == Decimal("0.00")
        assert s["expected_balance"] == Decimal("1000.00")

    def test_cash_refund_subtracted(self, db, org, branch):
        _mk_payment(db, org.id, branch.id, PaymentMethod.CASH, amount=Decimal("3000"))
        _mk_return(db, org.id, branch.id, PaymentMethod.CASH, Decimal("500"))
        db.commit()
        s = summarise_channel(
            db, organization_id=org.id, branch_id=branch.id,
            session_date=date.today(), method="CASH", detail_key="",
            opening_balance=Decimal("2000"),
        )
        assert s["total_refunds"] == Decimal("500.00")
        assert s["expected_balance"] == Decimal("4500.00")  # 2000 + 3000 - 500


class TestMpesaChannelIsolation:
    def test_till_and_pochi_are_separate(self, db, org, branch):
        _mk_payment(db, org.id, branch.id, PaymentMethod.MPESA,
                    amount=Decimal("10000"), detail="TILL")
        _mk_payment(db, org.id, branch.id, PaymentMethod.MPESA,
                    amount=Decimal("4000"), detail="POCHI")
        db.commit()

        till = summarise_channel(
            db, organization_id=org.id, branch_id=branch.id,
            session_date=date.today(), method="MPESA", detail_key="TILL",
            opening_balance=Decimal("5000"),
        )
        pochi = summarise_channel(
            db, organization_id=org.id, branch_id=branch.id,
            session_date=date.today(), method="MPESA", detail_key="POCHI",
            opening_balance=Decimal("3000"),
        )
        assert till["total_received"] == Decimal("10000.00")
        assert till["expected_balance"] == Decimal("15000.00")
        assert pochi["total_received"] == Decimal("4000.00")
        assert pochi["expected_balance"] == Decimal("7000.00")
        # Sum of independent channels, no double counting
        assert till["total_received"] + pochi["total_received"] == Decimal("14000.00")


class TestCloseEndpointMultiChannel:
    def test_close_with_multi_channel_actuals(self, client, auth_headers, db, org, branch):
        # Open session with Cash 2000, Till 5000
        r = client.post("/api/v1/daily-sessions/open", headers=auth_headers, json={
            "branch_id": str(branch.id),
            "channels": [
                {"method": "CASH", "detail": None, "opening_balance": 2000},
                {"method": "MPESA", "detail": "TILL", "opening_balance": 5000},
            ],
        })
        assert r.status_code == 201, r.text
        session_id = r.json()["id"]

        # Make one cash and one till payment
        _mk_payment(db, org.id, branch.id, PaymentMethod.CASH, amount=Decimal("3000"))
        _mk_payment(db, org.id, branch.id, PaymentMethod.MPESA,
                    amount=Decimal("8000"), detail="TILL")
        db.commit()

        # Close with actuals
        r = client.post(f"/api/v1/daily-sessions/{session_id}/close",
            headers=auth_headers, json={
                "closing_channels": [
                    {"method": "CASH", "detail": None, "actual_balance": 4900},
                    {"method": "MPESA", "detail": "TILL", "actual_balance": 13000},
                ],
            })
        assert r.status_code == 200, r.text
        body = r.json()
        # Cash expected 2000+3000 = 5000, actual 4900 → -100 variance
        cash_ch = next(c for c in body["channels"] if c["method"] == "CASH")
        assert cash_ch["expected_balance"] == "5000.00"
        assert cash_ch["variance"] == "-100.00"
        # Till expected 5000+8000 = 13000, actual 13000 → 0
        till_ch = next(c for c in body["channels"]
                       if c["method"] == "MPESA" and c["detail"] == "TILL")
        assert till_ch["variance"] == "0.00"


class TestBackwardCompatibility:
    def test_legacy_open_cash_only(self, client, auth_headers, branch):
        r = client.post("/api/v1/daily-sessions/open", headers=auth_headers, json={
            "branch_id": str(branch.id),
            "opening_cash": 1500,
        })
        assert r.status_code == 201, r.text
        # A CASH channel row should have been created
        assert len(r.json()["channels"]) == 1
        assert r.json()["channels"][0]["method"] == "CASH"

    def test_legacy_close_actual_cash_only(self, client, auth_headers, db, org, branch):
        r = client.post("/api/v1/daily-sessions/open", headers=auth_headers, json={
            "branch_id": str(branch.id), "opening_cash": 1000,
        })
        sid = r.json()["id"]
        r = client.post(f"/api/v1/daily-sessions/{sid}/close",
                        headers=auth_headers, json={"actual_cash": 1000})
        assert r.status_code == 200
        # Legacy mirrored fields still populated
        assert r.json()["actual_cash"] == "1000.00"


class TestZeroOpening:
    def test_open_with_zero_balances(self, client, auth_headers, branch):
        r = client.post("/api/v1/daily-sessions/open", headers=auth_headers, json={
            "branch_id": str(branch.id),
            "open_with_zero_balances": True,
        })
        assert r.status_code == 201
        assert r.json()["opening_cash"] == "0.00"


class TestCurrentEndpoint:
    def test_current_returns_null_when_no_open_session(self, client, auth_headers, branch):
        r = client.get(f"/api/v1/daily-sessions/current?branch_id={branch.id}",
                       headers=auth_headers)
        assert r.status_code == 200
        assert r.json() is None

    def test_current_returns_open_session(self, client, auth_headers, branch):
        client.post("/api/v1/daily-sessions/open", headers=auth_headers,
                    json={"branch_id": str(branch.id), "opening_cash": 0})
        r = client.get(f"/api/v1/daily-sessions/current?branch_id={branch.id}",
                       headers=auth_headers)
        assert r.status_code == 200
        assert r.json() is not None
        assert r.json()["status"] == "OPEN"