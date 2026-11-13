"""
M-Pesa Daraja client.

Port from AJX HOTEL SYSTEM, unchanged for retail use.
"""
import base64
from datetime import datetime

import httpx
from fastapi import HTTPException


DARAJA_BASE_URLS = {
    "sandbox": "https://sandbox.safaricom.co.ke",
    "production": "https://api.safaricom.co.ke",
}


# ============================================================
# BASIC HELPERS
# ============================================================

def get_daraja_base_url(env: str) -> str:
    env = (env or "sandbox").lower().strip()
    if env not in DARAJA_BASE_URLS:
        raise HTTPException(status_code=400, detail="mpesa_env must be sandbox or production")
    return DARAJA_BASE_URLS[env]


def normalize_phone(phone: str) -> str:
    """Convert common Kenyan phone formats to 254XXXXXXXXX."""
    if not phone:
        raise HTTPException(status_code=400, detail="Phone number is required")

    digits = "".join(ch for ch in str(phone) if ch.isdigit())

    if digits.startswith("254"):
        normalized = digits
    elif digits.startswith("0") and len(digits) == 10:
        normalized = "254" + digits[1:]
    elif len(digits) == 9:
        normalized = "254" + digits
    else:
        raise HTTPException(
            status_code=400,
            detail="Invalid phone number format. Use 0712345678 or 254712345678.",
        )

    if len(normalized) != 12:
        raise HTTPException(status_code=400, detail="Invalid phone number length")

    return normalized


def build_stk_password(shortcode: str, passkey: str, timestamp: str) -> str:
    raw = f"{shortcode}{passkey}{timestamp}"
    return base64.b64encode(raw.encode("utf-8")).decode("utf-8")


def current_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


# ============================================================
# OAUTH
# ============================================================

def fetch_oauth_token(
    consumer_key: str,
    consumer_secret: str,
    env: str = "sandbox",
    timeout_seconds: int = 10,
) -> dict:
    if not consumer_key or not consumer_secret:
        raise HTTPException(
            status_code=400,
            detail="consumer_key and consumer_secret are required",
        )

    base_url = get_daraja_base_url(env)
    url = f"{base_url}/oauth/v1/generate?grant_type=client_credentials"

    auth_bytes = f"{consumer_key}:{consumer_secret}".encode("utf-8")
    auth_header = base64.b64encode(auth_bytes).decode("utf-8")

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(
                url,
                headers={"Authorization": f"Basic {auth_header}", "Accept": "application/json"},
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Unable to reach Daraja. Retry after checking provider connectivity.",
        )

    if resp.status_code != 200:
        raise HTTPException(
            status_code=400,
            detail=f"Daraja rejected the credential request (HTTP {resp.status_code}).",
        )

    try:
        data = resp.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Daraja returned an invalid response")

    if "access_token" not in data:
        raise HTTPException(
            status_code=400,
            detail="Daraja did not return an access_token. Check your consumer key and secret.",
        )

    return {
        "access_token": data["access_token"],
        "expires_in": data.get("expires_in", 3599),
    }


# ============================================================
# STK PUSH
# ============================================================

def initiate_stk_push(
    *,
    consumer_key: str,
    consumer_secret: str,
    shortcode: str,
    passkey: str,
    phone: str,
    amount: float,
    account_reference: str,
    transaction_desc: str,
    callback_url: str,
    env: str = "sandbox",
    method: str = "TILL",
    account_number: str | None = None,
    timeout_seconds: int = 15,
) -> dict:
    if not shortcode or not passkey:
        raise HTTPException(
            status_code=400,
            detail="Branch M-Pesa shortcode and passkey must be configured before STK Push can be used.",
        )

    normalized_phone = normalize_phone(phone)

    token_data = fetch_oauth_token(
        consumer_key=consumer_key,
        consumer_secret=consumer_secret,
        env=env,
    )
    access_token = token_data["access_token"]

    base_url = get_daraja_base_url(env)
    url = f"{base_url}/mpesa/stkpush/v1/processrequest"

    timestamp = current_timestamp()
    password = build_stk_password(shortcode, passkey, timestamp)

    method = (method or "TILL").upper()

    if method == "PAYBILL":
        transaction_type = "CustomerPayBillOnline"
        party_b = account_number or str(shortcode)
    else:
        transaction_type = "CustomerBuyGoodsOnline"
        party_b = str(account_number) if account_number else str(shortcode)

    payload = {
        "BusinessShortCode": str(shortcode),
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": transaction_type,
        "Amount": int(round(float(amount))),
        "PartyA": normalized_phone,
        "PartyB": party_b,
        "PhoneNumber": normalized_phone,
        "CallBackURL": callback_url,
        "AccountReference": (account_reference or "AJX")[:12],
        "TransactionDesc": (transaction_desc or "Payment")[:50],
    }

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(
                url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Daraja did not confirm the STK request response. Check transaction status before retrying.",
        )

    try:
        data = resp.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail=f"Daraja returned an invalid STK response (HTTP {resp.status_code}).",
        )

    if resp.status_code != 200:
        raise HTTPException(
            status_code=400,
            detail=f"Daraja rejected the STK request (HTTP {resp.status_code}): {resp.text}",
        )

    response_code = str(data.get("ResponseCode", ""))

    if response_code != "0":
        raise HTTPException(
            status_code=400,
            detail=(data.get("ResponseDescription") or data.get("errorMessage") or "STK Push rejected by Daraja"),
        )

    return {
        "merchant_request_id": data.get("MerchantRequestID"),
        "checkout_request_id": data.get("CheckoutRequestID"),
        "response_code": response_code,
        "response_description": data.get("ResponseDescription"),
        "customer_message": data.get("CustomerMessage"),
    }


# ============================================================
# STK QUERY
# ============================================================

def query_stk_status(
    *,
    consumer_key: str,
    consumer_secret: str,
    shortcode: str,
    passkey: str,
    checkout_request_id: str,
    env: str = "sandbox",
    timeout_seconds: int = 10,
) -> dict:
    if not checkout_request_id:
        raise HTTPException(status_code=400, detail="checkout_request_id is required")

    token_data = fetch_oauth_token(
        consumer_key=consumer_key,
        consumer_secret=consumer_secret,
        env=env,
    )
    access_token = token_data["access_token"]

    base_url = get_daraja_base_url(env)
    url = f"{base_url}/mpesa/stkpushquery/v1/query"

    timestamp = current_timestamp()
    password = build_stk_password(shortcode, passkey, timestamp)

    payload = {
        "BusinessShortCode": str(shortcode),
        "Password": password,
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id,
    }

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(
                url,
                json=payload,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
            )
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="Unable to reach Daraja to check payment status.")

    try:
        data = resp.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail=f"Daraja returned an invalid status response (HTTP {resp.status_code}).",
        )

    result_code = str(data.get("ResultCode", data.get("errorCode", "")))
    result_desc = data.get("ResultDesc") or data.get("errorMessage") or ""

    receipt_number = None
    callback_meta = None

    if isinstance(data.get("CallbackMetadata"), dict):
        callback_meta = data["CallbackMetadata"].get("Item")

    if callback_meta:
        for item in callback_meta:
            if item.get("Name") == "MpesaReceiptNumber":
                receipt_number = item.get("Value")

    return {
        "result_code": result_code,
        "result_desc": result_desc,
        "receipt_number": receipt_number,
        "checkout_request_id": checkout_request_id,
        "raw": data,
    }