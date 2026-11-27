"""
M-Pesa runtime configuration.

- Secrets at rest: encrypted via Fernet. Key comes from
  settings.MPESA_CREDENTIALS_KEY.
- Credential lookup: branch-level first, platform fallback if the
  branch has none configured.
- Callback URL: either settings.MPESA_CALLBACK_URL (legacy static) or
  derived from settings.MPESA_PUBLIC_BASE_URL.
"""
from __future__ import annotations

from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


_FERNET: Optional[Fernet] = None


def _get_fernet() -> Fernet:
    """Lazily build the Fernet from settings.MPESA_CREDENTIALS_KEY."""
    global _FERNET
    if _FERNET is not None:
        return _FERNET

    key = (settings.MPESA_CREDENTIALS_KEY or "").strip()
    if not key:
        raise RuntimeError(
            "MPESA_CREDENTIALS_KEY is not set. Generate one with:\n"
            "  python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\"\n"
            "and add it to backend/.env"
        )

    try:
        _FERNET = Fernet(key.encode())
    except Exception as exc:
        raise RuntimeError(
            "MPESA_CREDENTIALS_KEY is not a valid Fernet key "
            "(must be 32 URL-safe base64-encoded bytes)."
        ) from exc

    return _FERNET


def encrypt_secret(plaintext: str) -> str:
    """Return URL-safe base64 ciphertext."""
    return _get_fernet().encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    """Inverse of encrypt_secret. Raises ValueError on wrong key."""
    try:
        return _get_fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise ValueError(
            "Could not decrypt M-Pesa secret — MPESA_CREDENTIALS_KEY "
            "may have changed or the stored value is corrupt."
        ) from exc


def get_callback_url() -> str:
    """
    Priority:
      1. settings.MPESA_CALLBACK_URL (explicit override — matches pre-M1 behavior)
      2. settings.MPESA_PUBLIC_BASE_URL + standard path
    """
    static = (settings.MPESA_CALLBACK_URL or "").strip()
    if static:
        return static

    base = (settings.MPESA_PUBLIC_BASE_URL or "").strip().rstrip("/")
    if not base:
        raise RuntimeError(
            "Neither MPESA_CALLBACK_URL nor MPESA_PUBLIC_BASE_URL is set. "
            "Set one in backend/.env so Daraja has a URL to POST to."
        )
    return f"{base}/api/v1/webhooks/mpesa/stk-callback"


def get_platform_fallback() -> dict:
    """Returns platform-level credentials from settings, or {} if incomplete."""
    key = (settings.MPESA_PLATFORM_CONSUMER_KEY or "").strip()
    secret = (settings.MPESA_PLATFORM_CONSUMER_SECRET or "").strip()
    passkey = (settings.MPESA_PLATFORM_PASSKEY or "").strip()
    shortcode = (settings.MPESA_PLATFORM_SHORTCODE or "").strip()
    if not (key and secret and passkey and shortcode):
        return {}

    env = (settings.MPESA_PLATFORM_ENV or "sandbox").strip().lower()
    if env not in ("sandbox", "production"):
        env = "sandbox"

    return {
        "consumer_key": key,
        "consumer_secret": secret,
        "passkey": passkey,
        "shortcode": shortcode,
        "environment": env,
    }


def reset_fernet_cache() -> None:
    """Test helper — force the Fernet to rebuild from settings on next use."""
    global _FERNET
    _FERNET = None