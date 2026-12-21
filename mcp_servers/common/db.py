"""Least-privilege Supabase client factories, env loading, and KB utilities."""

from __future__ import annotations

import hashlib
import hmac
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional until deps installed
    load_dotenv = None

REPO_ROOT = Path(__file__).resolve().parents[2]
KB_DIR = REPO_ROOT / "data" / "knowledge_base"
MANIFEST_PATH = KB_DIR / "manifest.json"
EVAL_REPORTS_DIR = REPO_ROOT / "evals" / "reports"

# Load repo-root .env without overriding already-set process env vars.
if load_dotenv is not None:
    load_dotenv(REPO_ROOT / ".env", override=False)

# Configurable table / RPC names (override via .env if backend schema differs).
RPC_MATCH_CHUNKS = os.getenv("SUPABASE_RPC_MATCH_CHUNKS", "match_active_chunks")
TABLE_COURSES = os.getenv("SUPABASE_TABLE_COURSES", "courses")
TABLE_LEADS = os.getenv("SUPABASE_TABLE_LEADS", "leads")
TABLE_UNANSWERED = os.getenv("SUPABASE_TABLE_UNANSWERED", "unanswered_topics")
TABLE_CHAT_LOGS = os.getenv("SUPABASE_TABLE_CHAT_LOGS", "chat_logs")
TABLE_EVAL_RUNS = os.getenv("SUPABASE_TABLE_EVAL_RUNS", "eval_runs")
TABLE_HANDBOOK_VERSIONS = os.getenv("SUPABASE_TABLE_HANDBOOK_VERSIONS", "handbook_versions")

# Official published contact constants from Linkcode website KB.
OFFICIAL_PHONES = ["+91 9604430489", "+91 7057336919"]
OFFICIAL_WHATSAPP_URLS = ["https://wa.me/+919604430489", "https://wa.me/917057336919"]
OFFICIAL_EMAIL = "info@linkcode.in"


def sha256_lf(text: str) -> str:
    """Compute SHA-256 over LF-normalized UTF-8 text (Windows CRLF safe)."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def verify_ops_token(provided_token: str | None) -> bool:
    """Constant-time check for admin-only Ops MCP token. Fails closed if unset."""
    expected = os.getenv("OPS_ADMIN_TOKEN", "").strip()
    if not expected or not provided_token:
        return False
    return hmac.compare_digest(expected, provided_token.strip())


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
    """Append-only DB client for linkcode_leads_mcp (isolated from knowledge reads)."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = (
        os.getenv("SUPABASE_LEADS_KEY", "").strip()
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        or os.getenv("SUPABASE_ANON_KEY", "").strip()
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
    """Clear cached clients (useful in tests when env vars change)."""
    get_knowledge_client.cache_clear()
    get_leads_client.cache_clear()
    get_ops_client.cache_clear()
