"""
Extracts and decrypts M-Pesa credentials for a branch.
Falls back to platform-level env credentials if the branch has none.
Supports per-channel credentials (Till, Paybill, Pochi).
"""
from typing import Optional
from sqlalchemy.orm import Session
from fastapi import HTTPException

from app.models.branch import Branch
from app.core import mpesa_config


def get_branch_mpesa_credentials(
    db: Session,
    branch_id,
    channel_id: Optional[str] = None,
    channel_type: Optional[str] = None,
) -> dict:
    """
    Returns a dict with:
      consumer_key, consumer_secret, shortcode, passkey, environment,
      channels, channel_id, channel_type, till_number, account_number
    Raises HTTPException if nothing is configured.
    """
    branch = db.get(Branch, branch_id)
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    settings = branch.settings or {}
    mpesa = settings.get("mpesa") or {}

    # 1. Load root-level credentials
    ck = mpesa.get("consumer_key")
    cs_enc = mpesa.get("consumer_secret_encrypted")
    env = mpesa.get("environment", "sandbox")

    # 2. Fall back to platform env if not fully configured at branch level
    if not (ck and cs_enc):
        fb = mpesa_config.get_platform_fallback()
        if not fb:
            raise HTTPException(
                status_code=400,
                detail="M-Pesa API credentials are not configured for this branch or the platform.",
            )
        ck = fb["consumer_key"]
        cs = fb["consumer_secret"]
        env = fb["environment"]
        channels = []
        fallback_sc = fb["shortcode"]
        fallback_pk = fb["passkey"]
    else:
        try:
            cs = mpesa_config.decrypt_secret(cs_enc)
        except ValueError as e:
            raise HTTPException(status_code=500, detail=f"Failed to decrypt consumer secret: {e}")
        channels = mpesa.get("channels", [])
        fallback_sc = None
        fallback_pk = None

    # 3. Determine which channel is being used
    selected_channel = None
    if channel_id:
        selected_channel = next((c for c in channels if c.get("id") == channel_id), None)
    elif channel_type:
        want = str(channel_type).upper()
        selected_channel = next(
            (c for c in channels if str(c.get("type", "")).upper() == want),
            None,
        )
    if not selected_channel and channels:
        selected_channel = channels[0]

    # 4. Extract channel-specific values and decrypt passkey
    if selected_channel:
        resolved_channel_id = selected_channel.get("id")
        resolved_channel_type = str(selected_channel.get("type", "TILL")).upper()
        shortcode = str(selected_channel.get("shortcode") or "").strip()
        till_number = str(selected_channel.get("till_number") or "").strip() or None
        account_number = str(selected_channel.get("account_number") or "").strip() or None

        pk_enc = selected_channel.get("passkey_encrypted")
        if pk_enc:
            try:
                passkey = mpesa_config.decrypt_secret(pk_enc)
            except ValueError as e:
                raise HTTPException(status_code=500, detail=f"Failed to decrypt channel passkey: {e}")
        else:
            passkey = fallback_pk or ""
    else:
        resolved_channel_id = None
        resolved_channel_type = str(channel_type or "TILL").upper()
        shortcode = str(fallback_sc or "").strip()
        passkey = fallback_pk
        till_number = None
        account_number = None

    if not shortcode or not passkey:
        raise HTTPException(
            status_code=400,
            detail="M-Pesa shortcode/store number or passkey is missing for the selected channel.",
        )

    return {
        "consumer_key": ck,
        "consumer_secret": cs,
        "shortcode": shortcode,
        "passkey": passkey,
        "environment": env,
        "channels": channels,
        "channel_id": resolved_channel_id,
        "channel_type": resolved_channel_type,
        "till_number": till_number,
        "account_number": account_number,
    }