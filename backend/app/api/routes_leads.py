"""DPDP Act 2023 compliant lead capture endpoint (separate unbundled 18+ & Privacy consent)."""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.guardrails.l1_turnstile_ratelimit import verify_turnstile
from backend.app.guardrails.l2_input_sanitizer import sanitize_user_query
from mcp_servers.common.schemas import CallbackLeadInput
from mcp_servers.linkcode_leads_mcp.validators import validate_callback_lead

router = APIRouter(prefix="/api", tags=["leads"])

INDIAN_E164_RE = re.compile(r"^\+91[6-9]\d{9}$")
BASIC_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


class LeadSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=100)
    phone_e164: str = Field(..., description="Indian mobile number in E.164 format (+91XXXXXXXXXX)")
    email: str | None = Field(default=None, max_length=150)
    interested_course: str | None = Field(default=None, max_length=120)
    preferred_mode: Literal["online", "offline", "undecided"] | None = "undecided"
    note: str | None = Field(default=None, max_length=400)
    session_id: str | None = Field(default=None, max_length=120)
    consent_privacy: bool
    confirmed_18_plus: bool
    consent_version: str = Field(default="dpdp-v1.0", max_length=32)
    turnstile_token: str | None = None

    @field_validator("phone_e164")
    @classmethod
    def validate_indian_phone(cls, v: str) -> str:
        cleaned = re.sub(r"[\s-]", "", v.strip())
        if re.fullmatch(r"[6-9]\d{9}", cleaned):
            cleaned = "+91" + cleaned
        if not INDIAN_E164_RE.fullmatch(cleaned):
            raise ValueError("Phone must be a valid Indian mobile number in +91[6-9]XXXXXXXXX format.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        email = v.strip().lower()
        if not BASIC_EMAIL_RE.fullmatch(email):
            raise ValueError("Invalid email address format.")
        return email


@router.post("/leads", status_code=status.HTTP_201_CREATED)
async def submit_lead(payload: LeadSubmission, request: Request) -> dict:
    settings = request.app.state.settings
    bridge = request.app.state.bridge
    notifier = request.app.state.resend_client
    limiter = request.app.state.rate_limiter

    # Explicit DPDP Act 2023 checks (unbundled affirmative consent)
    if not payload.consent_privacy:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Privacy Notice consent (consent_privacy=true) is required under DPDP Act 2023.",
        )
    if not payload.confirmed_18_plus:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Age confirmation (confirmed_18_plus=true) is required. Under-18 visitors should ask a parent/guardian to call LinkCode directly.",
        )

    client_ip = request.client.host if request.client else "unknown"
    allowed, limit_reason = limiter.check(f"lead:{payload.session_id or client_ip}", client_ip)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=limit_reason)

    turnstile_ok = await verify_turnstile(
        payload.turnstile_token,
        settings.turnstile_secret_key,
        remote_ip=client_ip,
        enabled=settings.feature_enable_turnstile,
    )
    if not turnstile_ok:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Turnstile verification failed.")

    clean_name = sanitize_user_query(payload.full_name, max_chars=100).text
    clean_course = sanitize_user_query(payload.interested_course, max_chars=120).text if payload.interested_course else "General Enquiry"
    clean_note = sanitize_user_query(payload.note, max_chars=400).text if payload.note else None

    validated_row, val_errors = validate_callback_lead(
        CallbackLeadInput(
            name=clean_name,
            phone=payload.phone_e164,
            email=payload.email,
            course_interest=clean_course,
            preferred_mode=payload.preferred_mode,
            notes=clean_note,
            session_id=payload.session_id,
            age_18_plus=payload.confirmed_18_plus,
            dpdp_consent=payload.consent_privacy,
            consent_version=payload.consent_version,
            source_channel="web_widget",
        )
    )
    if val_errors or validated_row is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="; ".join(val_errors) or "Invalid lead submission.",
        )

    result = await bridge.create_lead(validated_row)
    email_res = await notifier.send_lead_alert(result["lead"])
    return {
        "ok": True,
        "lead_id": result["lead"]["lead_id"],
        "stored": result["stored"],
        "notification": email_res,
        "message": (
            "Thank you! Your callback request has been recorded. A LinkCode counselor will reach out "
            "shortly. You can also call +91 9604430489 / +91 7057336919."
        ),
    }
