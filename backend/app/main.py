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
from app.api.v1 import subscription as subscription_router
from app.api.v1 import categories as categories_router
from app.api.v1 import wastage as wastage_router
from app.api.v1 import expenses as expenses_router
from app.api.v1 import daily_sessions as daily_sessions_router
from app.api.v1 import customers as customers_router
from app.api.v1 import settings as settings_router
from app.api.v1.webhooks import mpesa as mpesa_webhooks_router




app = FastAPI(
    title=settings.APP_NAME,
    version="0.1.0",
    description="AJX TRADEPRO — Wholesale • Retail • Inventory • Accounting",
    docs_url="/docs" if settings.APP_DEBUG else None,
    redoc_url=None,
)

# CORS first
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Subscription guard — runs AFTER CORS in the middleware chain
app.add_middleware(SubscriptionGuardMiddleware)

register_exception_handlers(app)

app.include_router(auth_router.router, prefix="/api/v1")
app.include_router(orgs_router.router, prefix="/api/v1")
app.include_router(branches_router.router, prefix="/api/v1")
app.include_router(users_router.router, prefix="/api/v1")
app.include_router(products_router.router, prefix="/api/v1")
app.include_router(suppliers_router.router, prefix="/api/v1")
app.include_router(purchases_router.router, prefix="/api/v1")
app.include_router(pos_router.router, prefix="/api/v1")
app.include_router(pos_held_router.router, prefix="/api/v1")
app.include_router(returns_router.router, prefix="/api/v1")
app.include_router(transfers_router.router, prefix="/api/v1")
app.include_router(repairs_router.router, prefix="/api/v1")
app.include_router(warranty_router.router, prefix="/api/v1")
app.include_router(reports_router.router, prefix="/api/v1")
app.include_router(subscription_router.router, prefix="/api/v1")
app.include_router(categories_router.router, prefix="/api/v1")
app.include_router(wastage_router.router, prefix="/api/v1")
app.include_router(expenses_router.router, prefix="/api/v1")
app.include_router(daily_sessions_router.router, prefix="/api/v1")
app.include_router(customers_router.router, prefix="/api/v1")
app.include_router(settings_router.router, prefix="/api/v1")
app.include_router(mpesa_webhooks_router.router, prefix="/api/v1")


@app.get("/health", tags=["system"])
def health(db: Session = Depends(deps.get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "app": settings.APP_NAME, "version": "0.1.0"}