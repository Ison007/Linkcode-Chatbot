"""ADMIN-ONLY routes for Mode 2 Vision Staging Queue & ops metrics.

Delegates directly to mcp_servers/linkcode_vision_ingest_mcp/server.py — the ONLY MCP server
implemented in this repo. Every route fails closed unless ADMIN_API_TOKEN is configured and
matches the X-Admin-Token header in constant time.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from mcp_servers.linkcode_vision_ingest_mcp import server as vision_mcp
from mcp_servers.linkcode_vision_ingest_mcp.auth import verify_admin_token

router = APIRouter(prefix="/api/admin/vision", tags=["admin-vision"])


def _require_admin(x_admin_token: str | None) -> str:
    token = (x_admin_token or "").strip()
    try:
        verify_admin_token(token)
    except PermissionError as exc:
        env_tok = os.getenv("ADMIN_API_TOKEN", "").strip()
        code = status.HTTP_503_SERVICE_UNAVAILABLE if env_tok in ("", "change-me", "change-me-admin-token-for-vision-ingest") else status.HTTP_401_UNAUTHORIZED
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return token


class ExtractRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(..., min_length=1, max_length=180)
    card_id_suggestion: str = Field(default="flyer_staged_card", min_length=2, max_length=100)
    run_vlm: bool = False


class ConflictCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paddle_text: str
    vlm_json: dict[str, Any]
    source_filename: str = "flyer.png"
    card_id_suggestion: str = "flyer_staged_card"
    low_confidence_lines: list[dict[str, Any]] = Field(default_factory=list)


class ReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVED", "REJECTED"]
    reviewer_note: str = Field(default="", max_length=400)


class DraftGenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_id: str = Field(..., min_length=2, max_length=100)
    title: str = Field(..., min_length=2, max_length=160)
    approved_markdown: str = Field(..., min_length=20)
    vlm_json: dict[str, Any] = Field(default_factory=dict)
    source_url: str = "https://www.linkcode.in/"


@router.get("/ops-summary")
async def admin_ops_summary(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    _require_admin(x_admin_token)
    staging_dir = vision_mcp.LOCAL_STAGING_DIR
    queued_files = sorted(staging_dir.glob("*.json")) if staging_dir.exists() else []
    counts = {"PENDING": 0, "APPROVED": 0, "REJECTED": 0}
    for fp in queued_files:
        try:
            rec = json.loads(fp.read_text(encoding="utf-8"))
            st = rec.get("review_state", "PENDING")
            counts[st] = counts.get(st, 0) + 1
        except (OSError, json.JSONDecodeError):
            continue
    return {
        "ok": True,
        "staging_counts": counts,
        "bridge": request.app.state.bridge.ops_summary(),
    }


@router.get("/queue")
async def list_staging_queue(
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    _require_admin(x_admin_token)
    staging_dir = vision_mcp.LOCAL_STAGING_DIR
    items: list[dict[str, Any]] = []
    if staging_dir.exists():
        for fp in sorted(staging_dir.glob("*.json"), reverse=True):
            try:
                rec = json.loads(fp.read_text(encoding="utf-8"))
                rec["item_id"] = fp.stem
                items.append(rec)
            except (OSError, json.JSONDecodeError):
                continue
    return {"ok": True, "count": len(items), "items": items}


@router.post("/extract")
async def trigger_extract(
    body: ExtractRequest,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    token = _require_admin(x_admin_token)
    try:
        return vision_mcp.extract_image_dual_pass(
            filename=body.filename,
            admin_token=token,
            card_id_suggestion=body.card_id_suggestion,
            run_vlm=body.run_vlm,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flyer file not found in data/raw_flyers/.") from exc


@router.post("/check-conflicts")
async def check_conflicts(
    body: ConflictCheckRequest,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    token = _require_admin(x_admin_token)
    return vision_mcp.check_card_conflicts(
        admin_token=token,
        paddle_text=body.paddle_text,
        vlm_json=body.vlm_json,
        source_filename=body.source_filename,
        card_id_suggestion=body.card_id_suggestion,
        low_confidence_lines=body.low_confidence_lines,
    )


@router.post("/queue/{item_id}/review")
async def review_staged_item(
    item_id: str,
    body: ReviewDecisionRequest,
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    _require_admin(x_admin_token)
    if not item_id or "/" in item_id or "\\" in item_id or ".." in item_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid staging item_id.")
    target = (vision_mcp.LOCAL_STAGING_DIR / f"{item_id}.json").resolve()
    try:
        target.relative_to(vision_mcp.LOCAL_STAGING_DIR.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid path.") from exc
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Staged item not found.")

    rec = json.loads(target.read_text(encoding="utf-8"))
    rec["review_state"] = body.decision
    rec["reviewer_note"] = body.reviewer_note
    rec["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    target.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")

    # On human approval, write markdown card to extracted_flyers/ for next KB ingestion
    approved_md_path: Path | None = None
    if body.decision == "APPROVED" and rec.get("proposed_markdown"):
        out_dir = vision_mcp.REPO_ROOT / "data" / "knowledge_base" / "extracted_flyers"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_card = "".join(ch for ch in str(rec.get("card_id_suggestion", item_id)) if ch.isalnum() or ch in ("_", "-"))[:64]
        approved_md_path = out_dir / f"{safe_card or item_id}.md"
        approved_md_path.write_text(rec["proposed_markdown"], encoding="utf-8")
        # Sync linkcode_knowledge_mcp index immediately after human approval
        request.app.state.bridge.reload_knowledge()

    return {
        "ok": True,
        "item_id": item_id,
        "review_state": body.decision,
        "approved_card_path": str(approved_md_path) if approved_md_path else None,
    }


@router.post("/generate-drafts")
async def generate_drafts(
    body: DraftGenRequest,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict:
    token = _require_admin(x_admin_token)
    return vision_mcp.generate_training_drafts(
        admin_token=token,
        card_id=body.card_id,
        title=body.title,
        approved_markdown=body.approved_markdown,
        vlm_json=body.vlm_json,
        source_url=body.source_url,
    )
