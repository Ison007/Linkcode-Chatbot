"""Constant-time HMAC-SHA256 helpers for session integrity and Cal.com webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import time


def sign_value(value: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_hmac_signature(payload: bytes, provided_sig: str, secret: str) -> bool:
    if not secret or not provided_sig:
        return False
    sig = provided_sig.strip()
    if sig.lower().startswith("sha256="):
        sig = sig[7:]
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), sig.lower())


def create_session_token(session_id: str, secret: str, *, issued_at: int | None = None) -> str:
    ts = int(time.time()) if issued_at is None else issued_at
    body = f"{session_id}.{ts}"
    mac = sign_value(body, secret)
    return f"{body}.{mac}"


def verify_session_token(token: str, secret: str, *, max_age_s: int = 86_400) -> str | None:
    parts = token.split(".")
    if len(parts) != 3:
        return None
    session_id, ts_str, provided_mac = parts
    try:
        ts = int(ts_str)
    except ValueError:
        return None
    if abs(int(time.time()) - ts) > max_age_s:
        return None
    expected = sign_value(f"{session_id}.{ts_str}", secret)
    if not hmac.compare_digest(expected, provided_mac):
        return None
    return session_id
