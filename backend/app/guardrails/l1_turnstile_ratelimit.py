"""Layer 1 — Cloudflare Turnstile verification & hostel-NAT-safe sliding-window rate limiter."""

from __future__ import annotations

import time
from collections import defaultdict, deque

import httpx

TURNSTILE_VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


class SlidingWindowRateLimiter:
    """Generous IP bucket (safe for college hostels/Jio shared NAT) + strict per-session bucket."""

    def __init__(self, *, per_session_limit: int = 20, per_ip_limit: int = 120, window_s: int = 60) -> None:
        self.per_session_limit = per_session_limit
        self.per_ip_limit = per_ip_limit
        self.window_s = window_s
        self._sessions: dict[str, deque[float]] = defaultdict(deque)
        self._ips: dict[str, deque[float]] = defaultdict(deque)

    def _allow(self, bucket: deque[float], limit: int, now: float) -> bool:
        cutoff = now - self.window_s
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True

    def check(self, session_key: str, ip_address: str = "unknown") -> tuple[bool, str]:
        now = time.monotonic()
        if not self._allow(self._sessions[session_key], self.per_session_limit, now):
            return False, "session_rate_limit"
        if not self._allow(self._ips[ip_address], self.per_ip_limit, now):
            return False, "ip_rate_limit"
        return True, "ok"


async def verify_turnstile(
    token: str | None,
    secret_key: str,
    *,
    remote_ip: str | None = None,
    enabled: bool = False,
) -> bool:
    if not enabled:
        return True
    if not token or not secret_key:
        return False
    data = {"secret": secret_key, "response": token}
    if remote_ip:
        data["remoteip"] = remote_ip
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.post(TURNSTILE_VERIFY_URL, data=data)
            r.raise_for_status()
            return bool(r.json().get("success", False))
    except (httpx.HTTPError, ValueError):
        return False
