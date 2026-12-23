"""ADMIN-ONLY 1-click Course, Batch Timing, Announcement, Cal.com & Supabase RAG manager.

Security & Integrity:
  • Fails closed unless ADMIN_API_TOKEN is configured (non-placeholder) and matches X-Admin-Token.
  • NEVER mutates the 17 verbatim linkcode.in cards (manifest.json LF SHA-256 stays 17/17 clean!).
  • Stores structured admin edits in data/knowledge_base/admin_overrides.json AND writes verified
    Markdown override cards to data/knowledge_base/extracted_flyers/admin_*.md so HybridRetriever,
    linkcode_knowledge_mcp, AND Layer 6 verifier stay 100% synced in real time (zero restart!).
  • When Supabase is enabled, patches public.courses and offers 1-click atomic RAG promotion
    (creating a timestamped version_id so rollback_handbook_version() always works!).
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from backend.app.rag.ingestor import build_fallback_catalog, sync_to_supabase_atomic
from mcp_servers.common.db import PLACEHOLDER_TOKENS
from mcp_servers.linkcode_vision_ingest_mcp.auth import verify_admin_token

router = APIRouter(prefix="/api/admin/data", tags=["admin-data"])

SAFE_ID_RE = re.compile(r"^[a-z0-9_]{2,64}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _require_admin(x_admin_token: str | None) -> str:
    token = (x_admin_token or "").strip()
    try:
        verify_admin_token(token)
    except PermissionError as exc:
        env_tok = os.getenv("ADMIN_API_TOKEN", "").strip()
        code = (
            status.HTTP_503_SERVICE_UNAVAILABLE
            if env_tok in PLACEHOLDER_TOKENS
            else status.HTTP_401_UNAUTHORIZED
        )
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    return token


def _overrides_path(kb_dir: Path) -> Path:
    return kb_dir / "admin_overrides.json"


def _flyers_dir(kb_dir: Path) -> Path:
    d = kb_dir / "extracted_flyers"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load_overrides(kb_dir: Path) -> dict[str, Any]:
    path = _overrides_path(kb_dir)
    if not path.exists():
        return {"courses": {}, "announcement": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"courses": {}, "announcement": None}
        data.setdefault("courses", {})
        data.setdefault("announcement", None)
        return data
    except (OSError, json.JSONDecodeError):
        return {"courses": {}, "announcement": None}


def _save_overrides(kb_dir: Path, data: dict[str, Any]) -> None:
    _overrides_path(kb_dir).write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _render_course_override_md(title: str, card_id: str, ov: dict[str, Any]) -> str:
    lines = [
        f"# Verified Admin Update: {title}",
        f"Course Card ID: {card_id}",
        f"Updated At: {ov.get('updated_at', '')}",
        "",
        "## Latest Official Schedule & Fees (Admin Verified)",
    ]
    if ov.get("duration_text"):
        lines.append(f"- Duration: {ov['duration_text']}")
    if ov.get("learning_modes"):
        lines.append(f"- Learning Modes: {ov['learning_modes']}")
    if ov.get("batch_timings"):
        lines.append(f"- Batch Timings: {ov['batch_timings']}")
    if ov.get("next_batch_date"):
        lines.append(f"- Next Batch Start Date: {ov['next_batch_date']}")
    if ov.get("approved_fee_inr") is not None:
        lines.append(f"- Approved Fee: ₹{int(ov['approved_fee_inr']):,}")
    if ov.get("syllabus_pdf_url"):
        lines.append(f"- Syllabus PDF: {ov['syllabus_pdf_url']}")
    if ov.get("admin_notes"):
        lines.append("")
        lines.append("## Additional Verified Notes")
        lines.append(str(ov["admin_notes"]).strip())
    return "\n".join(lines) + "\n"


def _write_fallback_catalog(request: Request) -> None:
    cfg = request.app.state.settings
    cat = build_fallback_catalog(cfg.knowledge_base_dir, cfg)
    cfg.fallback_catalog_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.fallback_catalog_path.write_text(
        json.dumps(cat, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


async def _patch_supabase_course(request: Request, card_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    cfg = request.app.state.settings
    if not cfg.supabase_configured:
        return {"synced": False, "reason": "supabase_disabled"}
    headers = {
        "apikey": cfg.supabase_service_role_key,
        "Authorization": f"Bearer {cfg.supabase_service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    base = cfg.supabase_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.patch(
                f"{base}/rest/v1/courses",
                headers=headers,
                params={"card_id": f"eq.{card_id}"},
                json=patch,
            )
            r.raise_for_status()
            return {"synced": True, "updated_rows": len(r.json()) if isinstance(r.json(), list) else 1}
    except httpx.HTTPError as exc:
        return {"synced": False, "reason": f"supabase_error:{type(exc).__name__}"}


class CourseUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_text: str | None = Field(default=None, max_length=160)
    learning_modes: str | None = Field(default=None, max_length=160)
    batch_timings: str | None = Field(default=None, max_length=200)
    next_batch_date: str | None = Field(default=None, max_length=20)
    approved_fee_inr: int | None = Field(default=None, ge=0, le=1_000_000)
    syllabus_pdf_url: str | None = Field(default=None, max_length=400)
    admin_notes: str | None = Field(default=None, max_length=800)


class AnnouncementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=140)
    body: str = Field(..., min_length=5, max_length=1500)
    effective_from: str | None = Field(default=None, max_length=20)


class SyncRagRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    compute_embeddings: bool = False
    version_label: str | None = Field(default=None, max_length=40)


@router.get("/courses")
async def list_courses_for_admin(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    cfg = request.app.state.settings
    overrides = _load_overrides(cfg.knowledge_base_dir)
    base_catalog = request.app.state.bridge.list_courses()
    items = []
    for c in base_catalog.get("courses", []):
        cid = c["card_id"]
        ov = overrides["courses"].get(cid)
        items.append(
            {
                "card_id": cid,
                "title": c["title"].replace("Course Card: ", ""),
                "base_duration": c.get("duration"),
                "base_learning_modes": c.get("learning_modes"),
                "base_syllabus_pdf_url": c.get("syllabus_pdf_url"),
                "source_urls": c.get("source_urls", []),
                "override": ov,
                "has_override": ov is not None,
            }
        )
    return {
        "ok": True,
        "handbook_version": request.app.state.handbook_version,
        "kb_chunk_count": request.app.state.kb_chunk_count,
        "supabase_enabled": cfg.supabase_configured,
        "courses": items,
        "announcement": overrides.get("announcement"),
    }


@router.post("/courses/{card_id}")
async def update_course_override(
    card_id: str,
    body: CourseUpdateRequest,
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    if not SAFE_ID_RE.fullmatch(card_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid card_id.")

    card = request.app.state.bridge.get_card(card_id, expected_type="course")
    if not card.get("found"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown course card_id '{card_id}'.")

    clean_date = (body.next_batch_date or "").strip() or None
    if clean_date and not DATE_RE.fullmatch(clean_date):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="next_batch_date must be YYYY-MM-DD.")

    clean_pdf = (body.syllabus_pdf_url or "").strip() or None
    if clean_pdf and not clean_pdf.startswith("https://"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="syllabus_pdf_url must start with https://.")

    ov = {
        "duration_text": (body.duration_text or "").strip() or None,
        "learning_modes": (body.learning_modes or "").strip() or None,
        "batch_timings": (body.batch_timings or "").strip() or None,
        "next_batch_date": clean_date,
        "approved_fee_inr": body.approved_fee_inr,
        "syllabus_pdf_url": clean_pdf,
        "admin_notes": (body.admin_notes or "").strip() or None,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    cfg = request.app.state.settings
    overrides = _load_overrides(cfg.knowledge_base_dir)
    overrides["courses"][card_id] = ov
    _save_overrides(cfg.knowledge_base_dir, overrides)

    title = str(card.get("title", card_id)).replace("Course Card: ", "")
    md_path = _flyers_dir(cfg.knowledge_base_dir) / f"admin_{card_id}.md"
    md_path.write_text(_render_course_override_md(title, card_id, ov), encoding="utf-8")

    # Hot-reload BOTH HybridRetriever (/api/chat) and linkcode_knowledge_mcp (zero restart!)
    reload_info = request.app.state.reload_rag()
    _write_fallback_catalog(request)

    sb_patch: dict[str, Any] = {
        "updated_at": ov["updated_at"],
        "updated_by": "admin_ui",
    }
    for key in ("duration_text", "learning_modes", "batch_timings", "next_batch_date", "approved_fee_inr", "syllabus_pdf_url", "admin_notes"):
        if ov[key] is not None:
            sb_patch[key] = ov[key]
    sb_res = await _patch_supabase_course(request, card_id, sb_patch)

    return {
        "ok": True,
        "card_id": card_id,
        "override": ov,
        "override_markdown_file": str(md_path),
        "rag_reload": reload_info,
        "supabase_course_patch": sb_res,
    }


@router.post("/courses/{card_id}/reset")
async def reset_course_override(
    card_id: str,
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    if not SAFE_ID_RE.fullmatch(card_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid card_id.")

    cfg = request.app.state.settings
    overrides = _load_overrides(cfg.knowledge_base_dir)
    overrides["courses"].pop(card_id, None)
    _save_overrides(cfg.knowledge_base_dir, overrides)

    md_path = _flyers_dir(cfg.knowledge_base_dir) / f"admin_{card_id}.md"
    if md_path.exists():
        md_path.unlink()

    reload_info = request.app.state.reload_rag()
    sb_res = await _patch_supabase_course(
        request,
        card_id,
        {
            "batch_timings": None,
            "next_batch_date": None,
            "approved_fee_inr": None,
            "admin_notes": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "updated_by": "admin_reset",
        },
    )
    return {"ok": True, "card_id": card_id, "rag_reload": reload_info, "supabase_course_patch": sb_res}


@router.post("/announcement")
async def save_announcement(
    body: AnnouncementRequest,
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    eff = (body.effective_from or "").strip() or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not DATE_RE.fullmatch(eff):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="effective_from must be YYYY-MM-DD.")

    ann = {
        "title": body.title.strip(),
        "body": body.body.strip(),
        "effective_from": eff,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    cfg = request.app.state.settings
    overrides = _load_overrides(cfg.knowledge_base_dir)
    overrides["announcement"] = ann
    _save_overrides(cfg.knowledge_base_dir, overrides)

    md_text = (
        f"# Verified LinkCode Announcement: {ann['title']}\n"
        f"Effective Date: {ann['effective_from']}\n"
        f"Updated At: {ann['updated_at']}\n\n"
        f"## Official Notice\n{ann['body']}\n"
    )
    md_path = _flyers_dir(cfg.knowledge_base_dir) / "admin_announcement.md"
    md_path.write_text(md_text, encoding="utf-8")
    reload_info = request.app.state.reload_rag()
    return {"ok": True, "announcement": ann, "rag_reload": reload_info}


@router.post("/announcement/clear")
async def clear_announcement(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    cfg = request.app.state.settings
    overrides = _load_overrides(cfg.knowledge_base_dir)
    overrides["announcement"] = None
    _save_overrides(cfg.knowledge_base_dir, overrides)
    md_path = _flyers_dir(cfg.knowledge_base_dir) / "admin_announcement.md"
    if md_path.exists():
        md_path.unlink()
    reload_info = request.app.state.reload_rag()
    return {"ok": True, "rag_reload": reload_info}


@router.post("/reload-rag")
async def hot_reload_rag(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    info = request.app.state.reload_rag()
    _write_fallback_catalog(request)
    return {"ok": True, "rag_reload": info}


@router.post("/sync-supabase-rag")
async def sync_supabase_rag(
    body: SyncRagRequest,
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    cfg = request.app.state.settings
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    label = re.sub(r"[^a-zA-Z0-9_-]", "", (body.version_label or "admin").strip()) or "admin"
    ver_id = f"{request.app.state.handbook_version}+{label}-{stamp}" if cfg.supabase_configured else None
    try:
        res = await sync_to_supabase_atomic(
            cfg,
            compute_embeddings=body.compute_embeddings,
            version_id_override=ver_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Supabase RAG sync failed: {exc}",
        ) from exc
    return {"ok": True, "sync": res}


@router.get("/integrations-status")
async def integrations_status(
    request: Request,
    x_admin_token: str | None = Header(default=None, alias="X-Admin-Token"),
) -> dict[str, Any]:
    _require_admin(x_admin_token)
    cfg = request.app.state.settings
    slots = await request.app.state.bridge.fetch_demo_slots(days_ahead=7)
    booking = request.app.state.bridge.get_booking_info()
    return {
        "ok": True,
        "supabase": {
            "enabled": cfg.supabase_configured,
            "flag_on": cfg.feature_enable_supabase,
            "url_set": bool(cfg.supabase_url),
            "service_key_set": bool(cfg.supabase_service_role_key),
            "anon_key_set": bool(cfg.supabase_anon_key),
        },
        "calcom": {
            "api_key_set": bool(os.getenv("CALCOM_API_KEY", "").strip() or cfg.calcom_api_key),
            "event_type_id_set": bool(os.getenv("CALCOM_EVENT_TYPE_ID", "").strip() or cfg.calcom_event_type_id),
            "webhook_secret_set": bool(cfg.calcom_webhook_secret),
            "booking_url": booking.get("booking_url"),
            "slots_source": slots.get("source"),
            "slots_count": len(slots.get("slots") or []),
            "sample_slots": (slots.get("slots") or [])[:6],
            "note": slots.get("note"),
        },
        "resend": {
            "configured": request.app.state.resend_client.configured,
            "counselor_alert_email": cfg.counselor_alert_email,
        },
        "rag": {
            "handbook_version": request.app.state.handbook_version,
            "kb_card_count": request.app.state.kb_card_count,
            "kb_chunk_count": request.app.state.kb_chunk_count,
            "retrieval_mode": "hybrid" if cfg.supabase_configured else "bm25_local",
        },
    }
