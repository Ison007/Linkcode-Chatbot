"""Least-privilege Supabase client factories, staging REST client, env loading, and KB utilities.

Unifies:
  • Knowledge MCP read-only anon client (get_knowledge_client)
  • Leads MCP isolated append-only client (get_leads_client — NO anon fallback!)
  • Ops MCP admin client + fail-closed constant-time OPS_ADMIN_TOKEN check
  • Vision Ingest MCP REST staging client (SupabaseStagingClient)
"""

from __future__ import annotations

import hashlib
import hmac
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional
    load_dotenv = None

if getattr(sys, "frozen", False):
    REPO_ROOT = Path(sys.executable).resolve().parent
else:
    REPO_ROOT = Path(__file__).resolve().parents[2]
KB_DIR = REPO_ROOT / "data" / "knowledge_base"
MANIFEST_PATH = KB_DIR / "manifest.json"
EVAL_REPORTS_DIR = REPO_ROOT / "evals" / "reports"

if load_dotenv is not None:
    load_dotenv(REPO_ROOT / ".env", override=False)

# Schema defaults aligned with supabase/migrations/001_core_schema.sql - 005_vision_staging_tables.sql
RPC_MATCH_CHUNKS = os.getenv("SUPABASE_RPC_MATCH_CHUNKS", "match_active_chunks")
RPC_ROLLBACK_HANDBOOK = os.getenv("SUPABASE_RPC_ROLLBACK_HANDBOOK", "rollback_handbook_version")
TABLE_COURSES = os.getenv("SUPABASE_TABLE_COURSES", "courses")
TABLE_LEADS = os.getenv("SUPABASE_TABLE_LEADS", "leads")
TABLE_UNANSWERED = os.getenv("SUPABASE_TABLE_UNANSWERED", "unanswered_topics")
TABLE_CHAT_LOGS = os.getenv("SUPABASE_TABLE_CHAT_LOGS", "chat_logs")
TABLE_EVAL_RUNS = os.getenv("SUPABASE_TABLE_EVAL_RUNS", "eval_runs")
TABLE_HANDBOOK_VERSIONS = os.getenv("SUPABASE_TABLE_HANDBOOK_VERSIONS", "handbook_versions")

OFFICIAL_PHONES = ["+91 9604430489", "+91 7057336919"]
OFFICIAL_WHATSAPP_URLS = ["https://wa.me/+919604430489", "https://wa.me/917057336919"]
OFFICIAL_EMAIL = "info@linkcode.in"

PLACEHOLDER_TOKENS = {
    "",
    "change-me",
    "change-me-ops-token",
    "change-me-admin-token-for-vision-ingest",
    "change-me-ops-token-for-admin-mcp",
}


def sha256_lf(text: str) -> str:
    """Compute SHA-256 over LF-normalized UTF-8 text (Windows CRLF safe)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def verify_ops_token(provided_token: str | None) -> bool:
    """Constant-time check for admin-only Ops MCP token. Fails closed if unset or placeholder."""
    expected = os.getenv("OPS_ADMIN_TOKEN", "").strip()
    if expected in PLACEHOLDER_TOKENS or not provided_token:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), provided_token.strip().encode("utf-8"))


def _create_supabase_client(url: str, key: str) -> Any | None:
    if not url or not key:
        return None
    try:
        from supabase import create_client
    except ImportError:
        return None
    return create_client(url, key)


@lru_cache(maxsize=1)
def get_knowledge_client() -> Any | None:
    """Read-only Supabase client (anon key only) for linkcode_knowledge_mcp."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_ANON_KEY", "").strip()
    return _create_supabase_client(url, key)


@lru_cache(maxsize=1)
def get_leads_client() -> Any | None:
    """Append-only DB client for linkcode_leads_mcp (NO anon fallback — RLS revokes anon writes)."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_LEADS_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    return _create_supabase_client(url, key)


@lru_cache(maxsize=1)
def get_ops_client() -> Any | None:
    """Admin DB client for linkcode_ops_mcp (requires explicit ops/service key)."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_OPS_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    )
    return _create_supabase_client(url, key)


def clear_client_caches() -> None:
    """Clear cached Supabase clients (useful in tests when env vars change)."""
    get_knowledge_client.cache_clear()
    get_leads_client.cache_clear()
    get_ops_client.cache_clear()


class SupabaseStagingClient:
    """Writes strictly to admin-only Mode 2 staging tables via direct REST httpx (zero anon leaks)."""

    def __init__(self, url: str | None = None, service_role_key: str | None = None) -> None:
        self.url = (url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.service_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

    @property
    def configured(self) -> bool:
        return bool(self.url and self.service_key)

    def _headers(self) -> dict[str, str]:
        return {
            "apikey": self.service_key,
            "Authorization": f"Bearer {self.service_key}",
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    def fetch_course_by_card_id(self, card_id: str) -> dict[str, Any] | None:
        if not self.configured:
            return None
        with httpx.Client(timeout=8.0) as client:
            r = client.get(
                f"{self.url}/rest/v1/{TABLE_COURSES}",
                headers=self._headers(),
                params={"card_id": f"eq.{card_id}", "select": "*", "limit": "1"},
            )
            r.raise_for_status()
            rows = r.json()
            return rows[0] if rows else None

    def insert_staged_extraction(self, payload: dict[str, Any], flags: list[dict[str, Any]]) -> dict[str, Any]:
        if not self.configured:
            return {"stored": "local_only", "reason": "SUPABASE_URL/SUPABASE_SERVICE_ROLE_KEY not configured"}
        with httpx.Client(timeout=10.0) as client:
            r = client.post(f"{self.url}/rest/v1/staged_vision_extractions", headers=self._headers(), json=payload)
            r.raise_for_status()
            row = r.json()[0]
            ext_id = row["extraction_id"]
            if flags:
                flag_rows = [
                    {
                        "extraction_id": ext_id,
                        "severity": f["severity"],
                        "code": f["code"],
                        "message": f["message"],
                        "paddle_value": f.get("paddle_value"),
                        "vlm_value": f.get("vlm_value"),
                        "catalog_value": f.get("catalog_value"),
                    }
                    for f in flags
                ]
                fr = client.post(f"{self.url}/rest/v1/conflict_flags", headers=self._headers(), json=flag_rows)
                fr.raise_for_status()
            return {"stored": "supabase", "extraction_id": ext_id}
