"""Async read-only Cal.com availability client with TTL caching.

Design rule: NEVER expose booking creation/write endpoints here.
Final confirmation always happens inside Cal.com's official UI so the LLM
cannot hallucinate fake "Your demo is booked!" confirmations.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from mcp_servers.common.db import OFFICIAL_EMAIL, OFFICIAL_PHONES, OFFICIAL_WHATSAPP_URLS
from mcp_servers.common.schemas import DemoSlot, DemoSlotsOutput, OfficialBookingUrlOutput

_DEFAULT_CALCOM_API_BASE = "https://api.cal.com/v2"
_CALCOM_API_VERSION = "2024-09-04"

# In-memory TTL cache keyed by (event_type_id, days_ahead).
_CACHE: dict[tuple[str, int], tuple[float, DemoSlotsOutput]] = {}


def _cache_ttl_seconds() -> int:
    try:
        return max(10, int(os.getenv("CALCOM_CACHE_TTL_SECONDS", "45")))
    except ValueError:
        return 45


def clear_slots_cache() -> None:
    _CACHE.clear()


def get_official_booking_info() -> OfficialBookingUrlOutput:
    booking_url = os.getenv("CALCOM_BOOKING_URL", "").strip() or None
    return OfficialBookingUrlOutput(
        booking_url=booking_url,
        configured=booking_url is not None,
        whatsapp_urls=list(OFFICIAL_WHATSAPP_URLS),
        phones=list(OFFICIAL_PHONES),
        email=OFFICIAL_EMAIL,
    )


async def fetch_available_demo_slots(days_ahead: int = 7) -> DemoSlotsOutput:
    days_ahead = max(1, min(30, int(days_ahead)))
    api_key = os.getenv("CALCOM_API_KEY", "").strip()
    event_type_id = os.getenv("CALCOM_EVENT_TYPE_ID", "").strip()
    booking_url = os.getenv("CALCOM_BOOKING_URL", "").strip() or None
    api_base = os.getenv("CALCOM_API_BASE", _DEFAULT_CALCOM_API_BASE).rstrip("/")

    if not api_key or not event_type_id:
        return DemoSlotsOutput(
            source="unconfigured",
            event_type_id=event_type_id or None,
            booking_url=booking_url,
            slots=[],
            note=(
                "Live Cal.com availability is not configured yet "
                "(missing CALCOM_API_KEY or CALCOM_EVENT_TYPE_ID). "
                "Direct visitors to the official booking URL, WhatsApp, or phone."
            ),
        )

    cache_key = (event_type_id, days_ahead)
    now_mono = time.monotonic()
    ttl = _cache_ttl_seconds()
    cached = _CACHE.get(cache_key)
    if cached and (now_mono - cached[0]) < ttl:
        return cached[1].model_copy(update={"source": "calcom_cache"})

    start_dt = datetime.now(timezone.utc)
    end_dt = start_dt + timedelta(days=days_ahead)

    params = {
        "eventTypeId": event_type_id,
        "start": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": end_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "cal-api-version": _CALCOM_API_VERSION,
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{api_base}/slots", params=params, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.HTTPError as exc:
        return DemoSlotsOutput(
            source="calcom_error",
            event_type_id=event_type_id,
            booking_url=booking_url,
            slots=[],
            note=f"Could not reach Cal.com availability endpoint ({exc.__class__.__name__}). Share the booking URL directly.",
        )

    slots = _parse_calcom_slots(payload, booking_url=booking_url)
    output = DemoSlotsOutput(
        source="calcom_live",
        event_type_id=event_type_id,
        booking_url=booking_url,
        slots=slots,
        note="Slots are live previews only. Confirm booking inside Cal.com's official UI.",
    )
    _CACHE[cache_key] = (now_mono, output)
    return output


def _parse_calcom_slots(payload: dict[str, Any], booking_url: str | None) -> list[DemoSlot]:
    """Parse Cal.com v2 `{data: {YYYY-MM-DD: [{start: ...}]}}` response safely."""
    data = payload.get("data", {})
    raw_slots_map = data.get("slots", data) if isinstance(data, dict) else {}
    parsed: list[DemoSlot] = []

    if isinstance(raw_slots_map, dict):
        for date_key in sorted(raw_slots_map.keys()):
            entries = raw_slots_map.get(date_key) or []
            for entry in entries:
                start_val = entry.get("start") or entry.get("time") if isinstance(entry, dict) else None
                end_val = entry.get("end") if isinstance(entry, dict) else None
                if not start_val:
                    continue
                label = _format_slot_label(str(start_val))
                parsed.append(
                    DemoSlot(
                        start_utc=str(start_val),
                        end_utc=str(end_val) if end_val else None,
                        label=label,
                        booking_url=booking_url,
                    )
                )
    return parsed[:20]


def _format_slot_label(iso_ts: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return dt.strftime("%a, %d %b %Y %H:%M UTC")
    except ValueError:
        return iso_ts
