"""
Background job: closes any OPEN session whose session_date is before
"today" in the branch's timezone, and any OPEN cashier shift whose
session has ended. Runs once at startup (to catch missed runs after a
restart) and then every 60 seconds.

Idempotent: safe to run any number of times. Sessions that are already
CLOSED or AUTO_CLOSED, and shifts already CLOSED, are skipped.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.branch import Branch
from app.models.daily_session import DailySession
from app.models.enums import PaymentMethod
from app.models.session_payment_channel import SessionPaymentChannel
from app.services.branch_time import branch_today
from app.services.cashier_shift import close_all_open_shifts_for_stale_sessions
from app.services.session_finance import summarise_channel

logger = logging.getLogger(__name__)

_TICK_SECONDS = 60


async def _sweep_once() -> None:
    """Run one cleanup pass. Safe to call any time, any number of times."""
    db = SessionLocal()
    try:
        # 1. Close stale Daily Sessions
        open_sessions = db.execute(
            select(DailySession).where(DailySession.status == "OPEN")
        ).scalars().all()

        # Group branch_ids so we can look up timezones once per branch.
        branch_ids = {s.branch_id for s in open_sessions} if open_sessions else set()
        branches = {
            b.id: b
            for b in db.execute(
                select(Branch).where(Branch.id.in_(branch_ids))
            ).scalars().all()
        } if branch_ids else {}

        now_utc = datetime.now(timezone.utc)
        closed_sessions = 0

        for session in open_sessions:
            branch = branches.get(session.branch_id)
            if not branch:
                continue  # orphaned session — skip, don't crash

            today = branch_today(branch.timezone)

            if session.session_date >= today:
                continue  # not stale yet

            # Compute final expected balances and close it
            channel_rows = db.execute(
                select(SessionPaymentChannel).where(
                    SessionPaymentChannel.session_id == session.id
                )
            ).scalars().all()

            for ch in channel_rows:
                summary = summarise_channel(
                    db,
                    organization_id=session.organization_id,
                    branch_id=session.branch_id,
                    session_date=session.session_date,
                    method=ch.method,
                    detail_key=ch.detail_key,
                    opening_balance=ch.opening_balance,
                )
                expected = Decimal(str(summary["expected_balance"]))
                ch.expected_balance = expected
                ch.actual_balance = None
                ch.variance = None
                ch.closed_at = now_utc
                ch.computed_at = now_utc

                # Keep legacy DailySession cash summary in sync
                if (
                    ch.method.strip().upper() == PaymentMethod.CASH.value
                    and not (ch.detail_key or "").strip()
                ):
                    session.expected_cash = expected
                    session.actual_cash = None
                    session.variance = None

            session.status = "CLOSED"
            session.close_type = "AUTO"
            session.auto_closed_at = now_utc
            session.closed_at = now_utc
            session.closed_by_user_id = None
            session.notes = "Auto-closed by system at end of business day."

            closed_sessions += 1

        # 2. Close stale cashier shifts (uses same transaction)
        closed_shifts = close_all_open_shifts_for_stale_sessions(db)

        if closed_sessions or closed_shifts:
            db.commit()
            logger.info(
                f"[session_scheduler] Auto-closed {closed_sessions} session(s), "
                f"{closed_shifts} shift(s)."
            )
        else:
            db.rollback()  # nothing changed

    except Exception as exc:
        db.rollback()
        logger.exception(f"[session_scheduler] Sweep failed: {exc}")
    finally:
        db.close()


async def run_session_scheduler() -> None:
    """Infinite loop. Called once at app startup."""
    # Run once immediately on startup (catches sessions missed during downtime)
    try:
        await _sweep_once()
    except Exception:
        logger.exception("[session_scheduler] Initial sweep failed (will retry)")

    # Then loop forever
    while True:
        try:
            await asyncio.sleep(_TICK_SECONDS)
            await _sweep_once()
        except asyncio.CancelledError:
            logger.info("[session_scheduler] Shutting down.")
            raise
        except Exception:
            logger.exception("[session_scheduler] Loop iteration failed (will retry)")