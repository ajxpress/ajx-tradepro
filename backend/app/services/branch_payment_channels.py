"""
Branch payment-channel configuration.

Stored at branch.settings['payment_channels'] — a list of channel dicts:
    {
        "id": "ch_<hex>",           # stable slug
        "method": "CASH" | "MPESA" | ...,  # PaymentMethod enum value
        "detail": None | "TILL" | "PAYBILL" | "POCHI" | ...,
        "display_name": "M-Pesa Till 4117234",
        "enabled": True
    }

If the key is absent, we return a single default CASH channel — this
preserves pre-upgrade behaviour (cash-only sessions).
"""
from __future__ import annotations

import secrets
from decimal import Decimal
from typing import Iterable, Optional
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.branch import Branch
from app.models.enums import PaymentMethod


DEFAULT_CASH_CHANNEL = {
    "id": "ch_cash",
    "method": PaymentMethod.CASH.value,
    "detail": None,
    "display_name": "Cash",
    "enabled": True,
}

# Uppercase, trimmed detail for matching; "" when no detail.
def _normalise_detail(detail: Optional[str]) -> str:
    if not detail:
        return ""
    return detail.strip().upper()


def _new_channel_id() -> str:
    return f"ch_{secrets.token_hex(4)}"


def _validate_channel(raw: dict) -> dict:
    """Validate and normalise a single channel dict."""
    if not isinstance(raw, dict):
        raise HTTPException(status_code=422, detail="Each channel must be an object")

    method = (raw.get("method") or "").strip().upper()
    try:
        method_enum = PaymentMethod(method)
    except ValueError:
        valid = [m.value for m in PaymentMethod]
        raise HTTPException(
            status_code=422,
            detail=f"Invalid payment method '{method}'. Valid: {valid}",
        )

    detail = raw.get("detail")
    if detail is not None:
        detail = detail.strip() or None
        if len(detail) > 200:
            raise HTTPException(status_code=422, detail="detail must be ≤ 200 chars")

    # Cash must not have a detail (single cash drawer per branch)
    if method_enum == PaymentMethod.CASH and detail is not None:
        raise HTTPException(
            status_code=422,
            detail="CASH channel must not have a detail. Use one CASH channel per branch.",
        )

    display_name = (raw.get("display_name") or "").strip()
    if not display_name:
        # Generate a sensible default
        if detail:
            display_name = f"{method_enum.value} {detail.title()}"
        else:
            display_name = method_enum.value.title()

    if len(display_name) > 100:
        raise HTTPException(status_code=422, detail="display_name must be ≤ 100 chars")

    channel_id = (raw.get("id") or "").strip() or _new_channel_id()
    if not channel_id.startswith("ch_"):
        raise HTTPException(status_code=422, detail="channel id must start with 'ch_'")

    enabled = bool(raw.get("enabled", True))

    return {
        "id": channel_id,
        "method": method_enum.value,
        "detail": detail,
        "display_name": display_name,
        "enabled": enabled,
    }


def _validate_collection(channels: Iterable[dict]) -> list[dict]:
    """Validate a full list of channels: uniqueness, at least one cash, etc."""
    validated = [_validate_channel(c) for c in channels]

    # Unique (method, detail_key)
    seen: dict[tuple[str, str], str] = {}
    for ch in validated:
        key = (ch["method"], _normalise_detail(ch["detail"]))
        if key in seen:
            raise HTTPException(
                status_code=422,
                detail=f"Duplicate channel: {ch['method']} / {ch['detail'] or '(none)'}",
            )
        seen[key] = ch["id"]

    # Unique channel ids
    ids: set[str] = set()
    for ch in validated:
        if ch["id"] in ids:
            raise HTTPException(status_code=422, detail=f"Duplicate channel id: {ch['id']}")
        ids.add(ch["id"])

    # Must have CASH
    if not any(ch["method"] == PaymentMethod.CASH.value for ch in validated):
        raise HTTPException(
            status_code=422,
            detail="At least one CASH channel is required for POS operations.",
        )

    return validated


def get_branch_channels(branch: Branch) -> list[dict]:
    """Return the branch's configured payment channels (or the CASH default)."""
    settings = branch.settings or {}
    raw = settings.get("payment_channels")
    if not raw:
        return [dict(DEFAULT_CASH_CHANNEL)]
    try:
        return _validate_collection(raw)
    except HTTPException:
        # Corrupt/malformed config — fall back to safe default rather than crash.
        return [dict(DEFAULT_CASH_CHANNEL)]


def get_enabled_channels(branch: Branch) -> list[dict]:
    return [c for c in get_branch_channels(branch) if c["enabled"]]


def set_branch_channels(branch: Branch, channels: Iterable[dict]) -> list[dict]:
    """Validate and persist. Returns the canonicalised list."""
    validated = _validate_collection(channels)
    settings = dict(branch.settings or {})  # copy — SQLAlchemy JSONB mutation detection
    settings["payment_channels"] = validated
    branch.settings = settings
    return validated


def find_channel(branch: Branch, channel_id: str) -> Optional[dict]:
    return next((c for c in get_branch_channels(branch) if c["id"] == channel_id), None)