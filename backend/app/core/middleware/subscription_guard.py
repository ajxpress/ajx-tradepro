from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


ALLOWED_WHEN_LOCKED = {
    "/api/v1/subscription",
    "/api/v1/auth",
    "/docs",
    "/openapi.json",
    "/health",
    "/redoc",
}


class SubscriptionGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if any(path.startswith(p) for p in ALLOWED_WHEN_LOCKED):
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        if not auth_header.startswith("Bearer "):
            return await call_next(request)

        try:
            # Import here so tests can patch SessionLocal globally
            from app.core.database import SessionLocal
            from app.core.security import decode_token
            from app.models.user import User
            from app.services.subscription import SubscriptionService

            token = auth_header.replace("Bearer ", "")
            claims = decode_token(token)
            user_id = claims.get("sub")
            if not user_id:
                return await call_next(request)

            db = SessionLocal()
            try:
                user = db.get(User, user_id)
                if not user:
                    return await call_next(request)

                org = user.organization
                if org and SubscriptionService.is_org_locked(db, org):
                    unpaid = SubscriptionService.get_unpaid_invoice(db, org)
                    return JSONResponse(
                        status_code=402,
                        content={
                            "error": "subscription_expired",
                            "message": "Subscription expired. Please pay to continue.",
                            "grace_ends": org.grace_period_ends_at.isoformat() if org.grace_period_ends_at else None,
                            "unpaid_invoice_id": str(unpaid.id) if unpaid else None,
                            "unpaid_amount": str(unpaid.amount) if unpaid else None,
                        },
                    )
            finally:
                db.close()
        except Exception:
            pass

        return await call_next(request)