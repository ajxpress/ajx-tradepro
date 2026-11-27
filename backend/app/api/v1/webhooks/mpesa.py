import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
# M1 UPDATE: Switched from MpesaTransaction to MpesaAttempt
from app.models.mpesa_attempt import MpesaAttempt
from app.models.subscription import SubscriptionPayment
from app.models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/webhooks/mpesa",
    tags=["M-Pesa Webhooks"],
)


@router.post("/stk-callback")
async def stk_callback(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Safaricom sends the STK Push confirmation here.

    We do NOT auto-complete the order here. Instead we record the result
    on the MpesaAttempt. The POS frontend polls /mpesa-status, which
    will see the result and finalize the order atomically.

    This avoids race conditions if two POS tabs poll simultaneously.
    """
    try:
        payload = await request.json()

        callback = payload.get("Body", {}).get("stkCallback", {})

        checkout_request_id = callback.get("CheckoutRequestID")
        merchant_request_id = callback.get("MerchantRequestID")
        result_code = callback.get("ResultCode")
        result_desc = callback.get("ResultDesc", "")

        logger.warning(
            "MPESA_CALLBACK_RECEIVED checkout_request_id=%s merchant_request_id=%s result_code=%s result_desc=%s",
            checkout_request_id,
            merchant_request_id,
            result_code,
            result_desc,
        )

        if not checkout_request_id:
            logger.error("M-Pesa callback has no CheckoutRequestID")
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        attempt = db.scalar(
            select(MpesaAttempt)
            .where(MpesaAttempt.checkout_request_id == checkout_request_id)
            .with_for_update()
        )

        if attempt is None:
            logger.error(
                "M-Pesa callback attempt NOT FOUND: checkout_request_id=%s",
                checkout_request_id,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        logger.warning(
            "MPESA_ATTEMPT_FOUND id=%s status=%s",
            attempt.id,
            attempt.status,
        )

        if attempt.status != "PENDING":
            logger.warning(
                "MPESA_CALLBACK_IGNORED attempt_id=%s status=%s",
                attempt.id,
                attempt.status,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        if result_code is None:
            logger.error(
                "M-Pesa callback has no ResultCode: checkout_request_id=%s",
                checkout_request_id,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        normalized_result_code = str(result_code)

        attempt.result_code = normalized_result_code
        attempt.result_desc = str(result_desc or "")
        attempt.callback_payload = json.loads(json.dumps(payload)) # Save as JSONB

        if normalized_result_code == "0":
            metadata = callback.get("CallbackMetadata", {}).get("Item", [])

            for item in metadata:
                if item.get("Name") == "MpesaReceiptNumber":
                    receipt = item.get("Value")
                    if receipt is not None:
                        attempt.mpesa_receipt = str(receipt)
                    break

            logger.warning(
                "MPESA_SUCCESS_CALLBACK_RECORDED attempt_id=%s checkout_request_id=%s receipt=%s status_remains=PENDING_FOR_POS_FINALIZATION",
                attempt.id,
                checkout_request_id,
                attempt.mpesa_receipt,
            )

        elif normalized_result_code in {"1032", "1037", "2001"}:
            attempt.status = "CANCELLED"
            attempt.finalized_at = datetime.now(timezone.utc)

        else:
            attempt.status = "FAILED"
            attempt.finalized_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(attempt)

        logger.warning(
            "MPESA_ATTEMPT_UPDATED id=%s status=%s result_code=%s receipt=%s",
            attempt.id,
            attempt.status,
            attempt.result_code,
            attempt.mpesa_receipt,
        )

    except Exception:
        db.rollback()
        logger.exception("MPESA_CALLBACK_PROCESSING_FAILED")

    return {"ResultCode": 0, "ResultDesc": "Accepted"}


@router.post("/subscription-callback")
async def subscription_mpesa_callback(payload: dict, db: Session = Depends(get_db)):
    """
    Called by Safaricom C2B confirmation webhook when a payment lands
    in the platform's Till/Paybill. Matches incoming payments to pending
    SubscriptionPayment requests and auto-approves them (M-Kopa style).
    """
    from decimal import Decimal

    # Standard C2B body — tolerate both shapes
    body = payload.get("Body", {}).get("stkCallback", payload)
    trans_id = body.get("TransID") or body.get("TransactID")
    amount = body.get("TransAmount") or body.get("Amount")
    bill_ref = body.get("BillRefNumber") or body.get("AccountReference")

    if not trans_id or not amount:
        return {"ResultCode": 0, "ResultDesc": "Ignored — missing fields"}

    try:
        amount_dec = Decimal(str(amount))
    except Exception:
        return {"ResultCode": 0, "ResultDesc": "Ignored — bad amount"}

    # Find a PENDING_REVIEW or AWAITING_PAYMENT request matching the amount
    candidates = db.execute(
        select(SubscriptionPayment).where(
            SubscriptionPayment.status.in_(["PENDING_REVIEW", "AWAITING_PAYMENT"]),
            SubscriptionPayment.payment_method == "MPESA",
        ).order_by(SubscriptionPayment.created_at.desc()).limit(50)
    ).scalars().all()

    matched = None
    for req in candidates:
        if req.payment_reference and req.payment_reference == trans_id:
            matched = req
            break
        if abs(float(req.expected_amount) - float(amount_dec)) < 0.01:
            if bill_ref and bill_ref.lower() in (req.payment_reference or "").lower():
                matched = req
                break

    if not matched:
        return {"ResultCode": 0, "ResultDesc": "No matching request"}

    # Move to PENDING_REVIEW so approve_payment() can process it
    if matched.status == "AWAITING_PAYMENT":
        matched.amount_submitted = amount_dec
        matched.payment_reference = trans_id
        matched.status = "PENDING_REVIEW"
        matched.submitted_at = datetime.now(timezone.utc)

    # Delegate to the canonical approve endpoint logic — it handles the
    # subscription creation, org status sync, and audit logging.
    from app.api.v1.subscriptions import approve_payment
    from app.schemas.subscription import PaymentReviewInput
    try:
        system_admin = db.execute(
            select(User).where(User.is_platform_admin.is_(True)).limit(1)
        ).scalar_one_or_none()
        if not system_admin:
            return {"ResultCode": 1, "ResultDesc": "No platform admin available for auto-approval attribution"}

        approve_payment(
            payment_id=matched.id,
            review=PaymentReviewInput(
                action="approve",
                review_message=f"Auto-approved via M-Pesa {trans_id}",
            ),
            db=db,
            current_user=system_admin,
        )
    except Exception as e:
        logger.exception("Subscription auto-approve failed")
        return {"ResultCode": 1, "ResultDesc": f"Approve failed: {e}"}

    return {"ResultCode": 0, "ResultDesc": "Payment applied"}