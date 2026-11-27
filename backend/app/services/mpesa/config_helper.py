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
    channel_id: Optional[str] = None
) -> dict:
    """
    Returns a dict with:
      consumer_key, consumer_secret, shortcode, passkey, environment,
      channels, channel_type, account_number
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
                detail="M-Pesa API credentials are not configured for this branch or the platform."
            )
        ck = fb["consumer_key"]
        cs = fb["consumer_secret"]
        env = fb["environment"]
        # If using fallback, we might not have channels in DB, so use fallback shortcode/passkey
        channels = []
        fallback_sc = fb["shortcode"]
        fallback_pk = fb["passkey"]
    else:
        # Decrypt root consumer secret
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
    elif channels:
        # Default to the first channel if none specified
        selected_channel = channels[0]

    # 4. Extract channel-specific shortcode and decrypt passkey
    if selected_channel:
        shortcode = selected_channel.get("shortcode")
        account_number = selected_channel.get("account_number")
        channel_type = selected_channel.get("type", "TILL")
        
        pk_enc = selected_channel.get("passkey_encrypted")
        if pk_enc:
            try:
                passkey = mpesa_config.decrypt_secret(pk_enc)
            except ValueError as e:
                raise HTTPException(status_code=500, detail=f"Failed to decrypt channel passkey: {e}")
        else:
            # Fallback if the channel has no passkey (should not happen normally)
            passkey = fallback_pk or ""
    else:
        # No channels configured, rely entirely on fallbacks
        shortcode = fallback_sc
        passkey = fallback_pk
        account_number = None
        channel_type = "TILL"

    if not shortcode or not passkey:
        raise HTTPException(
            status_code=400, 
            detail="M-Pesa shortcode or passkey is missing for the selected channel."
        )

    return {
        "consumer_key": ck,
        "consumer_secret": cs,
        "shortcode": shortcode,
        "passkey": passkey,
        "environment": env,
        "channels": channels,
        "channel_type": channel_type,
        "account_number": account_number,
    }