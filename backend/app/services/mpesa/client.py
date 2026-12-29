"""
Daraja HTTP client — STK push initiation and status query.

The client is stateless; it takes credentials per call so a single
instance can serve multiple branches. Token caching is handled by
oauth_cache so a hot path (many STK pushes) reuses one token per app.

Errors:
- MpesaError              — any M-Pesa-related failure
- MpesaAmbiguousError     — network timeout during STK; DO NOT blind-retry
"""
from __future__ import annotations

import base64
from datetime import datetime
from typing import Optional

import httpx

from .oauth_cache import get_base_url, get_token, invalidate


class MpesaError(Exception):
    """A known M-Pesa error (bad credentials, rejected STK, etc.)."""
    def __init__(self, message: str, *, provider_code: str = "", raw: Optional[dict] = None):
        super().__init__(message)
        self.provider_code = provider_code
        self.raw = raw or {}


class MpesaAmbiguousError(MpesaError):
    """Timeout after submission — provider state unknown, must reconcile before retry."""


def normalize_phone(phone: str) -> str:
    """
    Accepts 07XXXXXXXX, 01XXXXXXXX, 254XXXXXXXXX, +254XXXXXXXXX.
    Returns '254XXXXXXXXX'. Raises ValueError otherwise.
    """
    if phone is None:
        raise ValueError("Phone number is required")
    s = "".join(c for c in str(phone) if c.isdigit())
    if not s:
        raise ValueError("Phone contains no digits")

    if s.startswith("254") and len(s) == 12:
        return s
    if s.startswith("0") and len(s) == 10:
        return "254" + s[1:]
    if s.startswith("7") and len(s) == 9:
        return "254" + s
    if s.startswith("1") and len(s) == 9:
        return "254" + s
    raise ValueError(f"Unrecognized Kenyan phone number: {phone}")


def current_timestamp() -> str:
    return datetime.now().strftime("%Y%m%d%H%M%S")


def build_stk_password(shortcode: str, passkey: str, timestamp: str) -> str:
    raw = f"{shortcode}{passkey}{timestamp}".encode()
    return base64.b64encode(raw).decode()


class DarajaClient:
    """Stateless M-Pesa client."""

    def __init__(
        self,
        *,
        consumer_key: str,
        consumer_secret: str,
        shortcode: str,
        passkey: str,
        environment: str = "sandbox",
        timeout_seconds: int = 15,
    ):
        self.consumer_key = consumer_key
        self.consumer_secret = consumer_secret
        self.shortcode = str(shortcode).strip()
        self.passkey = passkey
        self.environment = (environment or "sandbox").lower()
        self.timeout = timeout_seconds

    # ---------------------------------------------------------------
    # STK push
    # ---------------------------------------------------------------
    def stk_push(
        self,
        *,
        phone: str,
        amount: int | float,
        account_reference: str,
        transaction_desc: str,
        callback_url: str,
        channel_type: str = "TILL",   # TILL | PAYBILL | POCHI
        account_number: Optional[str] = None,
        till_number: Optional[str] = None,
    ) -> dict:
        """
        Returns { merchant_request_id, checkout_request_id, customer_message, raw }.
        Raises MpesaError (known failure) or MpesaAmbiguousError (network timeout).
        """
        amount_int = int(round(float(amount)))
        if amount_int < 1:
            raise MpesaError("STK amount must be at least KES 1")

        normalized = normalize_phone(phone)

        channel_type = (channel_type or "TILL").upper()
        if channel_type == "PAYBILL":
            # Paybill: BusinessShortCode == PartyB == Paybill number;
            # AccountReference == customer/invoice account number.
            transaction_type = "CustomerPayBillOnline"
            party_b = self.shortcode
            account_ref = str(account_number or account_reference or "AJX").strip()[:12]
        elif channel_type == "TILL":
            # Buy Goods (Till): BusinessShortCode == Store Number (Head Office);
            # PartyB == Till Number (falls back to shortcode if same).
            transaction_type = "CustomerBuyGoodsOnline"
            party_b = str(till_number or self.shortcode).strip()
            account_ref = str(account_reference or "AJX").strip()[:12]
        elif channel_type == "POCHI":
            raise MpesaError(
                "Pochi la Biashara does not support direct Daraja STK Push. "
                "Ask the customer to pay to your Pochi number and enter the 10-character M-Pesa code manually."
            )
        else:
            raise MpesaError(f"Unsupported M-Pesa channel type: {channel_type}")

        token = get_token(
            consumer_key=self.consumer_key,
            consumer_secret=self.consumer_secret,
            environment=self.environment,
        )

        ts = current_timestamp()
        password = build_stk_password(self.shortcode, self.passkey, ts)

        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": ts,
            "TransactionType": transaction_type,
            "Amount": amount_int,
            "PartyA": normalized,
            "PartyB": party_b,
            "PhoneNumber": normalized,
            "CallBackURL": callback_url,
            "AccountReference": account_ref,
            "TransactionDesc": (transaction_desc or "Payment")[:50],
        }

        url = f"{get_base_url(self.environment)}/mpesa/stkpush/v1/processrequest"

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                )
        except (httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
            raise MpesaAmbiguousError(f"Daraja STK timeout: {exc}") from exc
        except httpx.RequestError as exc:
            raise MpesaError(f"Daraja STK network error: {exc}") from exc

        if resp.status_code == 401:
            invalidate(self.consumer_key, self.environment)
            raise MpesaError("Daraja rejected OAuth token (401) — cache cleared, retry")

        try:
            data = resp.json()
        except Exception:
            raise MpesaError(
                f"Daraja returned non-JSON STK response (HTTP {resp.status_code})"
            )

        if resp.status_code != 200:
            raise MpesaError(
                f"Daraja rejected STK (HTTP {resp.status_code}): {resp.text[:300]}",
                raw=data,
            )

        code = str(data.get("ResponseCode", ""))
        if code != "0":
            raise MpesaError(
                data.get("ResponseDescription") or data.get("errorMessage")
                or "STK Push rejected by Daraja",
                provider_code=code,
                raw=data,
            )

        return {
            "merchant_request_id": data.get("MerchantRequestID"),
            "checkout_request_id": data.get("CheckoutRequestID"),
            "customer_message": data.get("CustomerMessage"),
            "raw": data,
        }

    # ---------------------------------------------------------------
    # Status query
    # ---------------------------------------------------------------
    def query_status(self, *, checkout_request_id: str) -> dict:
        """
        Returns:
          {
            result_code: str,
            result_desc: str,
            receipt_number: Optional[str],
            is_final: bool,
            raw: dict,
          }
        """
        token = get_token(
            consumer_key=self.consumer_key,
            consumer_secret=self.consumer_secret,
            environment=self.environment,
        )

        ts = current_timestamp()
        password = build_stk_password(self.shortcode, self.passkey, ts)

        payload = {
            "BusinessShortCode": self.shortcode,
            "Password": password,
            "Timestamp": ts,
            "CheckoutRequestID": checkout_request_id,
        }

        url = f"{get_base_url(self.environment)}/mpesa/stkpushquery/v1/query"

        try:
            with httpx.Client(timeout=self.timeout) as client:
                resp = client.post(
                    url,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                    },
                )
        except (httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
            raise MpesaError(f"Daraja query timeout: {exc}") from exc
        except httpx.RequestError as exc:
            raise MpesaError(f"Daraja query network error: {exc}") from exc

        try:
            data = resp.json()
        except Exception:
            raise MpesaError(
                f"Daraja returned non-JSON query response (HTTP {resp.status_code})"
            )

        code = str(data.get("ResultCode") or data.get("errorCode") or "")
        desc = data.get("ResultDesc") or data.get("errorMessage") or ""

        receipt = None
        meta = data.get("CallbackMetadata") or {}
        for item in (meta.get("Item") or []):
            if item.get("Name") == "MpesaReceiptNumber":
                receipt = item.get("Value")
                break

        # Final codes: 0 = success, 1032 = cancelled, 1037 = timeout,
        # 2001 = wrong PIN, 2002 = store/till mismatch. 1 = generic fail.
        final_codes = {"0", "1", "1032", "1037", "2001", "2002"}

        return {
            "result_code": code,
            "result_desc": desc,
            "receipt_number": receipt,
            "is_final": code in final_codes,
            "raw": data,
        }