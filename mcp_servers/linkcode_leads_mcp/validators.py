"""DPDP Act 2023 validators and PII scrubbing for linkcode-leads-mcp."""

from __future__ import annotations

import re
from typing import Any

from mcp_servers.common.schemas import CallbackLeadInput

_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Scrub non-official emails & Indian mobile numbers including spaced/hyphenated formats.
_NON_OFFICIAL_EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@(?!linkcode\.in\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    re.IGNORECASE,
)
_SPACED_INDIAN_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)"
)
_OFFICIAL_PHONE_DIGITS = {"9604430489", "7057336919"}

_ALLOWED_UNANSWERED_CATEGORIES = {
    "missing_info",
    "fees_and_discounts",
    "batch_timings",
    "syllabus",
    "refund_privacy",
    "out_of_scope",
    "other",
}


def normalize_indian_phone(raw_phone: str) -> str | None:
    """Validate and normalize an Indian mobile number to +91XXXXXXXXXX."""
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "6789":
        return None
    return f"+91{digits}"


def is_valid_email(email: str) -> bool:
    return bool(_EMAIL_RE.match((email or "").strip()))


def _replace_non_official_phone(match: re.Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if digits in _OFFICIAL_PHONE_DIGITS:
        return raw
    return "[REDACTED_PHONE]"


def scrub_pii(text: str) -> str:
    """Strip personal emails and Indian phone numbers (including spaced/dashed variants)."""
    cleaned = _NON_OFFICIAL_EMAIL_RE.sub("[REDACTED_EMAIL]", text or "")
    cleaned = _SPACED_INDIAN_PHONE_RE.sub(_replace_non_official_phone, cleaned)
    return " ".join(cleaned.split())


def validate_callback_lead(payload: CallbackLeadInput) -> tuple[dict[str, Any] | None, list[str]]:
    """Enforce 18+ age gate, DPDP consent, name, Indian phone, and optional email.

    Returns dict matching supabase/migrations/001_core_schema.sql `public.leads` columns verbatim.
    """
    errors: list[str] = []

    name = " ".join(payload.name.strip().split())
    if len(name) < 2:
        errors.append("Name must contain at least 2 characters.")

    normalized_phone = normalize_indian_phone(payload.phone)
    if normalized_phone is None:
        errors.append("Phone must be a valid 10-digit Indian mobile number.")

    clean_email: str | None = None
    if payload.email and payload.email.strip():
        candidate = payload.email.strip().lower()
        if not is_valid_email(candidate):
            errors.append("Email address format is invalid.")
        else:
            clean_email = candidate

    if not payload.age_18_plus:
        errors.append("DPDP age gate failed: visitor must confirm they are 18+.")

    if not payload.dpdp_consent:
        errors.append("DPDP consent required: visitor must explicitly consent to callback processing.")

    if errors:
        return None, errors

    clean_notes = scrub_pii(payload.notes)[:400] if payload.notes else None
    record = {
        "session_id": payload.session_id,
        "full_name": name[:100],
        "phone_e164": normalized_phone,
        "email": clean_email,
        "interested_course": " ".join(payload.course_interest.strip().split())[:120],
        "preferred_mode": payload.preferred_mode or "undecided",
        "note": clean_notes,
        "confirmed_18_plus": True,
        "consent_privacy": True,
        "consent_version": payload.consent_version.strip()[:32] or "dpdp-v1.0",
        "source_channel": payload.source_channel.strip()[:40] or "web_widget",
        "status": "NEW",
    }
    return record, []


def sanitize_unanswered_category(category: str) -> str:
    clean = (category or "missing_info").strip().lower().replace(" ", "_")
    return clean if clean in _ALLOWED_UNANSWERED_CATEGORIES else "other"
