"""Fail-closed admin authentication & path-traversal guard for linkcode-vision-ingest-mcp."""

from __future__ import annotations

import hmac
import os
from pathlib import Path

PLACEHOLDER_TOKENS = {"", "change-me-admin-token-for-vision-ingest", "change-me"}


def verify_admin_token(provided_token: str) -> None:
    expected = os.getenv("ADMIN_API_TOKEN", "").strip()
    if expected in PLACEHOLDER_TOKENS:
        raise PermissionError("ADMIN_API_TOKEN is not configured — Vision Ingest MCP fails closed.")
    if not provided_token or not hmac.compare_digest(provided_token.encode("utf-8"), expected.encode("utf-8")):
        raise PermissionError("Invalid admin token for Vision Ingest MCP.")


def resolve_safe_flyer_path(filename: str, allowed_root: Path) -> Path:
    """Block ../ traversal, absolute paths, and symlink escapes outside data/raw_flyers/."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Only bare filenames inside data/raw_flyers/ are permitted.")
    root = allowed_root.resolve()
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Resolved path escapes allowed flyers directory.") from exc
    return candidate
