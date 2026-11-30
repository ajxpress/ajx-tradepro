import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.middleware.subscription_guard import SubscriptionGuardMiddleware

from app.api import deps
from app.api.v1 import auth as auth_router
from app.api.v1 import branches as branches_router
from app.api.v1 import organizations as orgs_router
from app.api.v1 import users as users_router
from app.api.v1 import products as products_router
from app.api.v1 import suppliers as suppliers_router
from app.api.v1 import purchases as purchases_router
from app.api.v1 import pos as pos_router
from app.api.v1 import pos_held as pos_held_router
from app.api.v1 import returns as returns_router
from app.api.v1 import transfers as transfers_router
from app.api.v1 import repairs as repairs_router
from app.api.v1 import warranty as warranty_router
from app.api.v1 import reports as reports_router
from app.api.v1 import categories as categories_router
from app.api.v1 import wastage as wastage_router
from app.api.v1 import expenses as expenses_router
from app.api.v1 import daily_sessions as daily_sessions_router
from app.api.v1 import customers as customers_router
from app.api.v1 import settings as settings_router
from app.api.v1.webhooks import mpesa as mpesa_webhooks_router
from app.api.v1 import payroll as payroll_router
from app.api.v1 import permissions as permissions_router
from app.api.v1 import impersonation as impersonation_router
from app.api.v1 import subscriptions as subscription_router
from app.api.v1 import platform as platform_router
from app.api.v1 import audit as audit_router
from app.api.v1 import stock as stock_router
from app.api.v1 import branch_payment_channels
# Phase 4B: cashier shifts
from app.api.v1 import cashier_shifts as cashier_shifts_router
# Phase 4C: cash transfers + adjustments
from app.api.v1 import cashier_transfers as cashier_transfers_router
from app.api.v1 import cash_adjustments as cash_adjustments_router

from app.core.audit_listener import register_audit_listeners
from app.services.session_scheduler import run_session_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup / shutdown lifecycle.
    - Startup: start the midnight session auto-close scheduler as a background task.
    - Shutdown: cancel the scheduler task and wait for it to exit cleanly.
    """
    scheduler_task = asyncio.create_task(run_session_scheduler())
    try:
        yield
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="AJX TRADEPRO — Wholesale • Retail • Inventory • Accounting",
    docs_url="/docs" if settings.APP_DEBUG else None,
    redoc_url=None,
    lifespan=lifespan,
)

# CORS first
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Subscription guard middleware (runs per-request, before routes)
app.add_middleware(SubscriptionGuardMiddleware)

register_exception_handlers(app)

# Register global audit listeners (fires on every DB insert/update/delete)
register_audit_listeners()

# ============================================================
# Always-allowed routes (login, org info, payments, admin, settings)
# These work even when the tenant's subscription is expired/suspended.
# ============================================================
app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(orgs_router.router, prefix="/api/v1")
app.include_router(branches_router.router, prefix="/api/v1")
app.include_router(users_router.router, prefix="/api/v1")
app.include_router(customers_router.router, prefix="/api/v1")
app.include_router(settings_router.router, prefix="/api/v1")
app.include_router(mpesa_webhooks_router.router, prefix="/api/v1")
app.include_router(daily_sessions_router.router, prefix="/api/v1")
app.include_router(cashier_shifts_router.router, prefix="/api/v1")       # Phase 4B
app.include_router(cashier_transfers_router.router, prefix="/api/v1")    # Phase 4C
app.include_router(cash_adjustments_router.router, prefix="/api/v1")     # Phase 4C
app.include_router(permissions_router.router, prefix="/api/v1")
app.include_router(impersonation_router.router, prefix="/api/v1")
app.include_router(subscription_router.router, prefix="/api/v1")
app.include_router(platform_router.router, prefix="/api/v1")
# Branch payment channel configuration — settings-level, always allowed
app.include_router(branch_payment_channels.router, prefix="/api/v1")

# ============================================================
# Tenant operational routes — blocked when subscription expired/suspended
# ============================================================
_operational = [Depends(deps.require_operational_access)]

app.include_router(pos_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(pos_held_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(products_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(categories_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(suppliers_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(purchases_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(returns_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(transfers_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(repairs_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(warranty_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(reports_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(wastage_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(expenses_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(payroll_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(audit_router.router, prefix="/api/v1", dependencies=_operational)
app.include_router(stock_router.router, prefix="/api/v1", dependencies=_operational)


@app.get("/health", tags=["system"])
def health(db: Session = Depends(deps.get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "app": settings.APP_NAME, "version": "0.1.0"}