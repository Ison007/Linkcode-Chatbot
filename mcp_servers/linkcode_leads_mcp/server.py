"""linkcode-leads-mcp — Public, validated append-only MCP server.

Tools exposed (NO read-all, NO list, NO update, NO delete tools):
- create_callback_request(...)
- log_unanswered_topic(topic_summary, category="missing_info", user_language="en")
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from fastmcp import FastMCP

from mcp_servers.common.db import TABLE_LEADS, TABLE_UNANSWERED, get_leads_client
from mcp_servers.common.schemas import (
    CallbackLeadInput,
    CallbackLeadOutput,
    UnansweredTopicInput,
    UnansweredTopicOutput,
)
from mcp_servers.linkcode_leads_mcp.validators import (
    sanitize_unanswered_category,
    scrub_pii,
    validate_callback_lead,
)

mcp = FastMCP("linkcode-leads-mcp")


def create_callback_request_service(payload: CallbackLeadInput) -> CallbackLeadOutput:
    record, errors = validate_callback_lead(payload)
    if errors or record is None:
        return CallbackLeadOutput(
            accepted=False,
            storage_mode="rejected",
            message="Callback request rejected due to validation/DPDP rules.",
            errors=errors,
        )

    ref_id = f"lead-{uuid.uuid4().hex[:12]}"
    client = get_leads_client()
    if client is None:
        return CallbackLeadOutput(
            accepted=True,
            reference_id=ref_id,
            storage_mode="dry_run",
            message=(
                "Lead passed validation and DPDP checks (dry_run mode: Supabase is not configured yet)."
            ),
        )

    try:
        db_record = {**record, "reference_id": ref_id}
        client.table(TABLE_LEADS).insert(db_record).execute()
        return CallbackLeadOutput(
            accepted=True,
            reference_id=ref_id,
            storage_mode="supabase",
            message="Callback request recorded. A Linkcode counselor will reach out.",
        )
    except Exception as exc:
        return CallbackLeadOutput(
            accepted=False,
            storage_mode="rejected",
            message="Could not persist callback request right now. Please contact +91 9604430489.",
            errors=[f"storage_error: {exc.__class__.__name__}"],
        )


def log_unanswered_topic_service(payload: UnansweredTopicInput) -> UnansweredTopicOutput:
    scrubbed = scrub_pii(payload.topic_summary)
    if len(scrubbed) < 3:
        return UnansweredTopicOutput(
            logged=False,
            storage_mode="rejected",
            scrubbed_summary=scrubbed,
            message="Topic summary is empty after sanitization.",
        )

    category = sanitize_unanswered_category(payload.category)
    lang = (payload.user_language or "en").strip().lower()[:20]
    row = {
        "topic_summary": scrubbed[:400],
        "category": category,
        "user_language": lang,
    }

    client = get_leads_client()
    if client is None:
        return UnansweredTopicOutput(
            logged=True,
            storage_mode="dry_run",
            scrubbed_summary=row["topic_summary"],
            message="Unanswered topic scrubbed and accepted (dry_run mode: Supabase not configured yet).",
        )

    try:
        client.table(TABLE_UNANSWERED).insert(row).execute()
        return UnansweredTopicOutput(
            logged=True,
            storage_mode="supabase",
            scrubbed_summary=row["topic_summary"],
            message="Unanswered topic logged safely without PII.",
        )
    except Exception as exc:
        return UnansweredTopicOutput(
            logged=False,
            storage_mode="rejected",
            scrubbed_summary=row["topic_summary"],
            message=f"Could not log unanswered topic ({exc.__class__.__name__}).",
        )


@mcp.tool()
def create_callback_request(
    name: str,
    phone: str,
    age_18_plus: bool,
    dpdp_consent: bool,
    course_interest: str = "General Enquiry",
    email: str | None = None,
    notes: str | None = None,
    source_channel: str = "web_widget",
) -> dict[str, Any]:
    """Validate and append a DPDP-compliant callback lead (requires 18+ and explicit consent)."""
    req = CallbackLeadInput(
        name=name,
        phone=phone,
        email=email,
        course_interest=course_interest,
        notes=notes,
        age_18_plus=age_18_plus,
        dpdp_consent=dpdp_consent,
        source_channel=source_channel,
    )
    return create_callback_request_service(req).model_dump()


@mcp.tool()
def log_unanswered_topic(
    topic_summary: str,
    category: str = "missing_info",
    user_language: str = "en",
) -> dict[str, Any]:
    """Log an unanswered admissions topic after scrubbing all personal emails and phone numbers."""
    req = UnansweredTopicInput(
        topic_summary=topic_summary,
        category=category,
        user_language=user_language,
    )
    return log_unanswered_topic_service(req).model_dump()


if __name__ == "__main__":
    mcp.run()
