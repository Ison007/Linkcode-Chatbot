"""Public-only MCP Service Bridge — wires the 3 public MCP servers cleanly into FastAPI.

STRICT SECURITY ISOLATION:
  • PUBLIC_MCP_SERVERS mounted here (safe for visitor-facing routes):
      1. linkcode_knowledge_mcp (read-only approved catalog, cards & hybrid card search)
      2. linkcode_scheduling_mcp (read-only Cal.com v2 TTL-cached slots + official booking link)
      3. linkcode_leads_mcp (validated DPDP append-only leads + PII-scrubbed unanswered log)
  • ADMIN_ONLY_MCP_SERVERS are NEVER imported or exposed in this bridge:
      - linkcode_ops_mcp (mounted strictly on /api/admin/ops/* behind OPS_ADMIN_TOKEN)
      - linkcode_vision_ingest_mcp (mounted strictly on /api/admin/vision/* behind ADMIN_API_TOKEN)
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.app.config import Settings
from backend.app.rag.retriever import HybridRetriever, RetrievalResult
from mcp_servers.common.schemas import UnansweredTopicInput
from mcp_servers.linkcode_knowledge_mcp import server as knowledge_mcp
from mcp_servers.linkcode_leads_mcp import server as leads_mcp
from mcp_servers.linkcode_scheduling_mcp import calcom_client as scheduling_mcp

logger = logging.getLogger(__name__)

PUBLIC_MCP_SERVERS: tuple[str, ...] = (
    "linkcode_knowledge_mcp",
    "linkcode_scheduling_mcp",
    "linkcode_leads_mcp",
)
ADMIN_ONLY_MCP_SERVERS: tuple[str, ...] = (
    "linkcode_ops_mcp",
    "linkcode_vision_ingest_mcp",
)
IMPLEMENTED_MCP_SERVERS: tuple[str, ...] = PUBLIC_MCP_SERVERS + ADMIN_ONLY_MCP_SERVERS
DEFERRED_MCP_SERVERS: tuple[str, ...] = ()


class PublicServiceBridge:
    def __init__(self, settings: Settings, retriever: HybridRetriever) -> None:
        self.settings = settings
        self.retriever = retriever
        self.local_leads: list[dict[str, Any]] = []
        self.local_booking_events: list[dict[str, Any]] = []
        self.local_chat_logs: list[dict[str, Any]] = []
        self.local_unanswered: list[dict[str, Any]] = []

    def _sb_headers(self, *, prefer: str = "return=representation") -> dict[str, str]:
        return {
            "apikey": self.settings.supabase_service_role_key,
            "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            "Content-Type": "application/json",
            "Prefer": prefer,
        }

    # --- 1. Knowledge MCP (read-only) ---
    async def search_knowledge(self, query: str, *, top_k: int | None = None) -> RetrievalResult:
        return await self.retriever.retrieve(query, top_k=top_k)

    def list_courses(self) -> dict[str, Any]:
        return knowledge_mcp.list_active_courses_service().model_dump()

    def get_card(self, card_id: str, *, expected_type: str | None = None) -> dict[str, Any]:
        return knowledge_mcp.get_card_service(card_id, expected_type=expected_type).model_dump()

    def search_cards_mcp(self, query: str, *, top_k: int = 5) -> dict[str, Any]:
        return knowledge_mcp.search_hybrid_cards_service(query=query, top_k=top_k).model_dump()

    def reload_knowledge(self) -> str:
        return knowledge_mcp.reload_knowledge_index()

    # --- 2. Scheduling MCP (read-only Cal.com v2 + official booking URL) ---
    async def fetch_demo_slots(self, *, days_ahead: int = 7) -> dict[str, Any]:
        out = await scheduling_mcp.fetch_available_demo_slots(days_ahead=days_ahead)
        data = out.model_dump()
        if not data.get("booking_url") and self.settings.calcom_booking_url:
            data["booking_url"] = self.settings.calcom_booking_url
        return data

    def get_booking_info(self) -> dict[str, Any]:
        data = scheduling_mcp.get_official_booking_info().model_dump()
        if not data.get("booking_url") and self.settings.calcom_booking_url:
            data["booking_url"] = self.settings.calcom_booking_url
            data["configured"] = True
        return data

    # --- 3. Leads MCP (validated DPDP append-only + PII-scrubbed unanswered log) ---
    async def save_chat_log(
        self,
        *,
        session_id: str,
        visitor_ip: str,
        query_redacted: str,
        reply_text: str,
        cited_ids: list[str],
        abstain: bool,
        action_hint: str,
        retrieval_mode: str,
        guardrail_stage: str,
        verifier_flags: list[str],
        latency_ms: int,
    ) -> None:
        record = {
            "session_id": session_id,
            "query_redacted": query_redacted,
            "reply_text": reply_text,
            "cited_ids": cited_ids,
            "abstain": abstain,
            "action_hint": action_hint,
            "retrieval_mode": retrieval_mode,
            "guardrail_stage": guardrail_stage,
            "verifier_flags": verifier_flags,
            "latency_ms": latency_ms,
        }
        if not self.settings.supabase_configured:
            if len(self.local_chat_logs) < 500:
                self.local_chat_logs.append(record)
            return

        ip_hash = hashlib.sha256(visitor_ip.encode("utf-8")).hexdigest()[:16]
        base = self.settings.supabase_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                await client.post(
                    f"{base}/rest/v1/chat_sessions",
                    headers=self._sb_headers(prefer="resolution=merge-duplicates"),
                    json={
                        "session_id": session_id,
                        "visitor_ip_hash": ip_hash,
                        "last_active_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                await client.post(
                    f"{base}/rest/v1/chat_logs",
                    headers=self._sb_headers(prefer="return=minimal"),
                    json=record,
                )
        except httpx.HTTPError as exc:
            logger.warning("Failed to persist chat log to Supabase: %s", exc)

    async def save_unanswered_topic(self, query_redacted: str, reason: str, top_bm25_score: float) -> None:
        # Run through Leads MCP scrubber/sanitizer even before REST write or local buffer
        mcp_out = leads_mcp.log_unanswered_topic_service(
            UnansweredTopicInput(
                topic_summary=query_redacted,
                category="missing_info",
                top_bm25_score=top_bm25_score,
            )
        )
        entry = {
            "query_redacted": mcp_out.scrubbed_summary,
            "reason": reason,
            "top_bm25_score": top_bm25_score,
        }
        if not self.settings.supabase_configured:
            if len(self.local_unanswered) < 500:
                self.local_unanswered.append(entry)
            return
        if mcp_out.storage_mode == "supabase":
            return
        base = self.settings.supabase_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                await client.post(
                    f"{base}/rest/v1/unanswered_topics",
                    headers=self._sb_headers(prefer="return=minimal"),
                    json=entry,
                )
        except httpx.HTTPError as exc:
            logger.warning("Failed to save unanswered topic: %s", exc)

    async def create_lead(self, lead_payload: dict[str, Any]) -> dict[str, Any]:
        lead_id = str(uuid.uuid4())
        row = {
            "lead_id": lead_id,
            "session_id": lead_payload.get("session_id"),
            "full_name": lead_payload["full_name"],
            "phone_e164": lead_payload["phone_e164"],
            "email": lead_payload.get("email"),
            "interested_course": lead_payload.get("interested_course"),
            "preferred_mode": lead_payload.get("preferred_mode") or "undecided",
            "note": lead_payload.get("note"),
            "consent_privacy": True,
            "confirmed_18_plus": True,
            "consent_version": lead_payload.get("consent_version", "dpdp-v1.0"),
            "consent_timestamp": datetime.now(timezone.utc).isoformat(),
            "source_channel": "web_widget",
            "status": "NEW",
        }
        if not self.settings.supabase_configured:
            self.local_leads.append(row)
            return {"stored": "local_memory", "lead": row}

        base = self.settings.supabase_url.rstrip("/")
        async with httpx.AsyncClient(timeout=6.0) as client:
            r = await client.post(
                f"{base}/rest/v1/leads",
                headers=self._sb_headers(),
                json=row,
            )
            r.raise_for_status()
            created = r.json()[0] if isinstance(r.json(), list) and r.json() else row
            return {"stored": "supabase", "lead": created}

    async def record_booking_event(self, event_row: dict[str, Any]) -> dict[str, Any]:
        if not self.settings.supabase_configured:
            if any(e.get("event_uid") == event_row["event_uid"] for e in self.local_booking_events):
                return {"stored": "duplicate_ignored", "event_uid": event_row["event_uid"]}
            self.local_booking_events.append(event_row)
            return {"stored": "local_memory", "event_uid": event_row["event_uid"]}

        base = self.settings.supabase_url.rstrip("/")
        async with httpx.AsyncClient(timeout=6.0) as client:
            r = await client.post(
                f"{base}/rest/v1/booking_events",
                headers=self._sb_headers(prefer="resolution=ignore-duplicates,return=representation"),
                json=event_row,
            )
            r.raise_for_status()
            return {"stored": "supabase", "event_uid": event_row["event_uid"]}

    def ops_summary(self) -> dict[str, Any]:
        return {
            "supabase_enabled": self.settings.supabase_configured,
            "local_chat_logs_count": len(self.local_chat_logs),
            "local_leads_count": len(self.local_leads),
            "local_unanswered_count": len(self.local_unanswered),
            "local_booking_events_count": len(self.local_booking_events),
            "public_mcp_servers": list(PUBLIC_MCP_SERVERS),
            "admin_only_mcp_servers": list(ADMIN_ONLY_MCP_SERVERS),
            "implemented_mcp_servers": list(IMPLEMENTED_MCP_SERVERS),
            "deferred_mcp_servers": list(DEFERRED_MCP_SERVERS),
        }
