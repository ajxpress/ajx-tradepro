import json
import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.mpesa_transaction import MpesaTransaction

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
    on the MpesaTransaction. The POS frontend polls /mpesa-status, which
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

        transaction = db.scalar(
            select(MpesaTransaction)
            .where(MpesaTransaction.checkout_request_id == checkout_request_id)
            .with_for_update()
        )

        if transaction is None:
            logger.error(
                "M-Pesa callback transaction NOT FOUND: checkout_request_id=%s",
                checkout_request_id,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        logger.warning(
            "MPESA_TRANSACTION_FOUND id=%s status=%s",
            transaction.id,
            transaction.status,
        )

        # Idempotency: ignore if already processed
        if transaction.status != "PENDING":
            logger.warning(
                "MPESA_CALLBACK_IGNORED transaction_id=%s status=%s",
                transaction.id,
                transaction.status,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        if result_code is None:
            logger.error(
                "M-Pesa callback has no ResultCode: checkout_request_id=%s",
                checkout_request_id,
            )
            return {"ResultCode": 0, "ResultDesc": "Accepted"}

        normalized_result_code = str(result_code)

        transaction.result_code = normalized_result_code
        transaction.result_desc = str(result_desc or "")
        transaction.raw_callback = json.dumps(payload)

        if normalized_result_code == "0":
            # Success: extract the receipt number from CallbackMetadata
            metadata = callback.get("CallbackMetadata", {}).get("Item", [])

            for item in metadata:
                if item.get("Name") == "MpesaReceiptNumber":
                    receipt = item.get("Value")
                    if receipt is not None:
                        transaction.mpesa_receipt_number = str(receipt)
                    break

            # Extract TransactionDate if present
            for item in metadata:
                if item.get("Name") == "TransactionDate":
                    transaction.transaction_date = str(item.get("Value", ""))
                    break

            logger.warning(
                "MPESA_SUCCESS_CALLBACK_RECORDED transaction_id=%s checkout_request_id=%s receipt=%s status_remains=PENDING_FOR_POS_FINALIZATION",
                transaction.id,
                checkout_request_id,
                transaction.mpesa_receipt_number,
            )

        elif normalized_result_code in {"1032", "1037", "2001"}:
            transaction.status = "CANCELLED"

        else:
            transaction.status = "FAILED"

        db.commit()
        db.refresh(transaction)

        logger.warning(
            "MPESA_TRANSACTION_UPDATED id=%s status=%s result_code=%s receipt=%s",
            transaction.id,
            transaction.status,
            transaction.result_code,
            transaction.mpesa_receipt_number,
        )

    except Exception:
        db.rollback()
        logger.exception("MPESA_CALLBACK_PROCESSING_FAILED")

    # Always acknowledge receipt to Safaricom
    return {"ResultCode": 0, "ResultDesc": "Accepted"}