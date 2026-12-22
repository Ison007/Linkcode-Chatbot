"""Cal.com webhook receiver with fail-closed constant-time HMAC-SHA256 verification."""

from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Header, HTTPException, Request, status

from backend.app.guardrails.hmac_security import verify_hmac_signature

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/calcom")
async def calcom_webhook(
    request: Request,
    x_cal_signature_256: str | None = Header(default=None, alias="X-Cal-Signature-256"),
) -> dict:
    settings = request.app.state.settings
    secret = settings.calcom_webhook_secret.strip()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CALCOM_WEBHOOK_SECRET is not configured — webhook fails closed.",
        )

    raw_body = await request.body()
    if not verify_hmac_signature(raw_body, x_cal_signature_256 or "", secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Cal.com HMAC-SHA256 signature.",
        )

    try:
        data = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed webhook JSON.") from exc

    payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    trigger_event = str(data.get("triggerEvent") or "UNKNOWN")
    event_uid = str(
        payload.get("uid")
        or hashlib.sha256(raw_body).hexdigest()[:32]
    )
    attendees = payload.get("attendees") or []
    attendee_email = attendees[0].get("email") if isinstance(attendees, list) and attendees and isinstance(attendees[0], dict) else None

    result = await request.app.state.bridge.record_booking_event(
        {
            "provider": "calcom",
            "event_uid": event_uid,
            "trigger_event": trigger_event,
            "attendee_email": attendee_email,
            "scheduled_at": payload.get("startTime"),
            "raw_payload": data,
            "signature_valid": True,
        }
    )
    return {"ok": True, **result}
