"""Direct Resend Free email client (lead & booking alerts — zero SMS OTP!)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)
RESEND_API_URL = "https://api.resend.com/emails"


class ResendClient:
    def __init__(self, api_key: str, from_email: str, counselor_email: str) -> None:
        self.api_key = api_key.strip()
        self.from_email = from_email
        self.counselor_email = counselor_email

    @property
    def configured(self) -> bool:
        return bool(self.api_key and self.counselor_email)

    async def send_lead_alert(self, lead: dict[str, Any]) -> dict[str, Any]:
        """Notify LinkCode counselors of a verified DPDP-consented demo callback lead."""
        if not self.configured:
            return {"sent": False, "reason": "resend_not_configured"}

        # Plain-text email avoids HTML injection from user-supplied notes/names
        body_text = (
            "New Linkcode-Chatbot Lead (DPDP Consent Recorded)\n"
            "------------------------------------------------\n"
            f"Lead ID: {lead.get('lead_id', 'local')}\n"
            f"Name: {lead.get('full_name', '')}\n"
            f"Phone: {lead.get('phone_e164', '')}\n"
            f"Email: {lead.get('email') or 'Not provided'}\n"
            f"Course: {lead.get('interested_course') or 'Undecided'}\n"
            f"Mode: {lead.get('preferred_mode') or 'undecided'}\n"
            f"Note: {lead.get('note') or '-'}\n"
            f"Consent Privacy: {lead.get('consent_privacy')} | 18+: {lead.get('confirmed_18_plus')}\n"
            f"Consent Version: {lead.get('consent_version', 'dpdp-v1.0')}\n"
        )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "from": self.from_email,
            "to": [self.counselor_email],
            "subject": f"[Linkcode Lead] {lead.get('full_name', 'Visitor')} — {lead.get('interested_course') or 'General Inquiry'}",
            "text": body_text,
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                r = await client.post(RESEND_API_URL, headers=headers, json=payload)
                r.raise_for_status()
                return {"sent": True, "id": r.json().get("id")}
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Resend lead notification failed: %s", exc)
            return {"sent": False, "reason": f"resend_error:{type(exc).__name__}"}
