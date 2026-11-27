"""
Per-(consumer_key, environment) OAuth token cache.

Daraja issues tokens valid for ~3600 seconds. We cache them in-process
with a safety margin so we never serve a token about to expire.

Key on consumer_key so multiple branches sharing a Daraja app but
different envs stay isolated. Same branch credentials → cache hit.
"""
from __future__ import annotations

import base64
import threading
import time
from typing import Optional

import httpx


_BASE_URLS = {
    "sandbox": "https://sandbox.safaricom.co.ke",
    "production": "https://api.safaricom.co.ke",
}

# Refresh this many seconds before actual expiry to avoid race at boundary.
_SAFETY_MARGIN = 300


class _TokenEntry:
    __slots__ = ("token", "expires_at")

    def __init__(self, token: str, expires_at: float):
        self.token = token
        self.expires_at = expires_at


_cache: dict[tuple[str, str], _TokenEntry] = {}
_lock = threading.Lock()


def get_base_url(environment: str) -> str:
    env = (environment or "sandbox").lower().strip()
    if env not in _BASE_URLS:
        raise ValueError(f"Invalid M-Pesa environment '{environment}'. Use sandbox or production.")
    return _BASE_URLS[env]


def invalidate(consumer_key: str, environment: str) -> None:
    with _lock:
        _cache.pop((consumer_key, environment), None)


def get_token(
    *,
    consumer_key: str,
    consumer_secret: str,
    environment: str = "sandbox",
    timeout_seconds: int = 10,
) -> str:
    key = (consumer_key, (environment or "sandbox").lower())
    now = time.monotonic()

    with _lock:
        entry = _cache.get(key)
        if entry and entry.expires_at > now + _SAFETY_MARGIN:
            return entry.token

    # Fetch outside the lock so slow network doesn't block other requests.
    base = get_base_url(environment)
    url = f"{base}/oauth/v1/generate?grant_type=client_credentials"
    auth = base64.b64encode(f"{consumer_key}:{consumer_secret}".encode()).decode()

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(
                url,
                headers={
                    "Authorization": f"Basic {auth}",
                    "Accept": "application/json",
                },
            )
    except httpx.RequestError as exc:
        raise RuntimeError(f"Daraja unreachable: {exc}") from exc

    if resp.status_code != 200:
        raise RuntimeError(
            f"Daraja OAuth rejected (HTTP {resp.status_code}): {resp.text[:200]}"
        )

    data = resp.json()
    token = data.get("access_token")
    if not token:
        raise RuntimeError(f"Daraja returned no access_token: {data}")

    expires_in = int(data.get("expires_in", 3599))
    with _lock:
        _cache[key] = _TokenEntry(token, now + expires_in)

    return token