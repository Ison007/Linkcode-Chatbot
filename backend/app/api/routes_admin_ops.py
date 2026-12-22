"""ADMIN-ONLY routes for linkcode_ops_mcp (flagged chats, eval scorecards, health, rollback).

SECURITY: Fails closed unless OPS_ADMIN_TOKEN is configured (non-placeholder) and matches
the X-Ops-Token header in constant time. Cloudflare Tunnel blocks ^/api/admin/.* at the edge.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.common.db import PLACEHOLDER_TOKENS, verify_ops_token
from mcp_servers.linkcode_ops_mcp import server as ops_mcp

router = APIRouter(prefix="/api/admin/ops", tags=["admin-ops"])


def _require_ops_token(x_ops_token: str | None) -> str:
    expected = os.getenv("OPS_ADMIN_TOKEN", "").strip()
    if expected in PLACEHOLDER_TOKENS:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OPS_ADMIN_TOKEN is not configured — Ops MCP fails closed.",
        )
    token = (x_ops_token or "").strip()
    if not verify_ops_token(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid OPS_ADMIN_TOKEN for Ops MCP.",
        )
    return token


class RollbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_version: str = Field(..., min_length=1, max_length=120)


@router.get("/flagged-chats")
async def get_flagged_chats(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    x_ops_token: str | None = Header(default=None, alias="X-Ops-Token"),
) -> dict[str, Any]:
    token = _require_ops_token(x_ops_token)
    res = ops_mcp.get_flagged_chats_service(admin_token=token, limit=limit).model_dump()
    if res["source"] == "unconfigured":
        # Include redacted local dev flagged logs so admins can inspect locally before Supabase is connected
        local_flagged = [
            log for log in request.app.state.bridge.local_chat_logs if log.get("guardrail_stage") != "ok"
        ][-limit:]
        res["local_dev_flagged_count"] = len(local_flagged)
        res["local_dev_items"] = local_flagged
    return res


@router.get("/eval-scorecard")
async def get_eval_scorecard(
    version: str | None = Query(default=None, max_length=120),
    x_ops_token: str | None = Header(default=None, alias="X-Ops-Token"),
) -> dict[str, Any]:
    token = _require_ops_token(x_ops_token)
    return ops_mcp.get_eval_scorecard_service(admin_token=token, version=version).model_dump()


@router.get("/system-health")
async def check_system_health(
    x_ops_token: str | None = Header(default=None, alias="X-Ops-Token"),
) -> dict[str, Any]:
    token = _require_ops_token(x_ops_token)
    res = await ops_mcp.check_system_health_service(admin_token=token)
    return res.model_dump()


@router.post("/rollback-handbook")
async def rollback_handbook(
    body: RollbackRequest,
    x_ops_token: str | None = Header(default=None, alias="X-Ops-Token"),
) -> dict[str, Any]:
    token = _require_ops_token(x_ops_token)
    return ops_mcp.rollback_handbook_version_service(
        admin_token=token,
        target_version=body.target_version,
    ).model_dump()
