"""ADMIN-ONLY FastMCP Server: linkcode_vision_ingest_mcp

Per project scope, THIS is the ONLY MCP server implemented (required for Mode 2 Vision Training).
The other 4 MCPs (knowledge, scheduling, leads, ops) remain unimplemented intentionally.

Tools exposed (ALL fail-closed behind constant-time ADMIN_API_TOKEN check):
  1. extract_image_dual_pass(filename, admin_token, card_id_suggestion, run_vlm=False)
  2. check_card_conflicts(admin_token, paddle_text, vlm_json, source_filename, card_id_suggestion)
  3. stage_extracted_card(...)
  4. generate_training_drafts(...)

NEVER mount this server on public web routes or public FastAPI bridges.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from mcp_servers.common.db import SupabaseStagingClient
from mcp_servers.linkcode_vision_ingest_mcp.auth import resolve_safe_flyer_path, verify_admin_token
from vision_pipeline.src.consensus_checker import check_consensus
from vision_pipeline.src.file_screener import screen_file
from vision_pipeline.src.layout_docling import parse_document_layout
from vision_pipeline.src.ocr_paddle import run_paddle_ocr
from vision_pipeline.src.preprocess import preprocess_image_file
from vision_pipeline.src.qa_synthesizer import filter_drafts, synthesize_deterministic_drafts
from vision_pipeline.src.vlm_qwen import run_qwen_vl_extract

if getattr(sys, "frozen", False):
    REPO_ROOT = Path(sys.executable).resolve().parent
else:
    REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_FLYERS_DIR = REPO_ROOT / "data" / "raw_flyers"
LOCAL_STAGING_DIR = REPO_ROOT / "data" / "training" / "mode2_auto_drafts" / "staging_queue"
STAGED_PAIRS_FILE = REPO_ROOT / "data" / "training" / "mode2_auto_drafts" / "staged_pairs.jsonl"
EXISTING_TRAIN_FILE = REPO_ROOT / "data" / "training" / "mode1_sft" / "train.jsonl"
LOCKED_EVAL_FILE = REPO_ROOT / "data" / "eval_locked" / "locked_100q.jsonl"


def extract_image_dual_pass(
    filename: str,
    admin_token: str,
    card_id_suggestion: str = "flyer_staged_card",
    run_vlm: bool = False,
) -> dict[str, Any]:
    """Screen file -> preprocess -> deterministic OCR/layout -> optional Qwen3-VL -> conflict report."""
    verify_admin_token(admin_token)
    safe_path = resolve_safe_flyer_path(filename, RAW_FLYERS_DIR)
    screening = screen_file(safe_path, allowed_root=RAW_FLYERS_DIR)
    if not screening.ok:
        return {"ok": False, "stage": "screening", "reason": screening.reason, "sha256": screening.sha256}

    if screening.mime_type == "application/pdf":
        layout = parse_document_layout(safe_path, allow_pymupdf_fallback=True)
        return {
            "ok": True,
            "file_sha256": screening.sha256,
            "mime_type": screening.mime_type,
            "layout": layout.to_dict(),
            "auto_ingest_allowed": False,
        }

    LOCAL_STAGING_DIR.mkdir(parents=True, exist_ok=True)
    clean_img = LOCAL_STAGING_DIR / f"{safe_path.stem}_clean.png"
    prep = preprocess_image_file(safe_path, output_path=clean_img)

    ocr_data: dict[str, Any] = {"engine": "skipped", "full_text": "", "low_confidence_lines": []}
    ocr_warning: str | None = None
    try:
        ocr_res = run_paddle_ocr(clean_img)
        ocr_data = ocr_res.to_dict()
        ocr_data["low_confidence_lines"] = [
            {"text": ln.text, "confidence": ln.confidence} for ln in ocr_res.low_confidence_lines
        ]
    except RuntimeError as exc:
        ocr_warning = str(exc)

    vlm_data: dict[str, Any] = {}
    vlm_warning: str | None = None
    if run_vlm:
        try:
            vlm_data = run_qwen_vl_extract(clean_img)
        except RuntimeError as exc:
            vlm_warning = str(exc)

    consensus = check_consensus(
        ocr_data.get("full_text", ""),
        vlm_data,
        source_filename=safe_path.name,
        card_id_suggestion=card_id_suggestion,
        low_confidence_lines=ocr_data.get("low_confidence_lines", []),
    )
    return {
        "ok": True,
        "file_sha256": screening.sha256,
        "mime_type": screening.mime_type,
        "preprocess": {"original": prep.original_size, "processed": prep.processed_size, "skew_deg": prep.skew_angle_deg},
        "ocr": ocr_data,
        "ocr_warning": ocr_warning,
        "vlm": vlm_data,
        "vlm_warning": vlm_warning,
        "consensus": consensus.to_dict(),
        "auto_ingest_allowed": False,
    }


def check_card_conflicts(
    admin_token: str,
    paddle_text: str,
    vlm_json: dict[str, Any],
    source_filename: str = "flyer.png",
    card_id_suggestion: str = "flyer_staged_card",
    low_confidence_lines: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run deterministic dual-pass conflict detection (also cross-checks Supabase catalog if configured)."""
    verify_admin_token(admin_token)
    db = SupabaseStagingClient()
    catalog_row = db.fetch_course_by_card_id(card_id_suggestion)
    report = check_consensus(
        paddle_text,
        vlm_json,
        source_filename=source_filename,
        card_id_suggestion=card_id_suggestion,
        low_confidence_lines=low_confidence_lines,
        catalog_row=catalog_row,
    )
    return report.to_dict()


def stage_extracted_card(
    admin_token: str,
    source_filename: str,
    file_sha256: str,
    mime_type: str,
    card_id_suggestion: str,
    proposed_markdown: str,
    consensus_status: str,
    flags: list[dict[str, Any]] | None = None,
    paddle_ocr_json: dict[str, Any] | None = None,
    vlm_structured_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist extracted flyer card strictly in PENDING staging queue (never publishes live!)."""
    verify_admin_token(admin_token)
    if consensus_status not in ("GREEN", "YELLOW", "RED"):
        raise ValueError("consensus_status must be GREEN, YELLOW, or RED")

    payload = {
        "source_filename": source_filename,
        "file_sha256": file_sha256,
        "mime_type": mime_type,
        "card_id_suggestion": card_id_suggestion,
        "proposed_markdown": proposed_markdown,
        "consensus_status": consensus_status,
        "review_state": "PENDING",
        "paddle_ocr_json": paddle_ocr_json or {},
        "vlm_structured_json": vlm_structured_json or {},
    }
    LOCAL_STAGING_DIR.mkdir(parents=True, exist_ok=True)
    local_file = LOCAL_STAGING_DIR / f"{file_sha256[:16]}.json"
    local_file.write_text(json.dumps({**payload, "flags": flags or []}, indent=2, ensure_ascii=False), encoding="utf-8")

    db_result = SupabaseStagingClient().insert_staged_extraction(payload, flags or [])
    return {"ok": True, "local_record": str(local_file), "db": db_result, "review_state": "PENDING"}


def generate_training_drafts(
    admin_token: str,
    card_id: str,
    title: str,
    approved_markdown: str,
    vlm_json: dict[str, Any],
    source_url: str = "https://www.linkcode.in/",
) -> dict[str, Any]:
    """Path 2B: synthesize, dedup, filter banned claims, and leakage-check draft SFT pairs."""
    verify_admin_token(admin_token)
    raw_drafts = synthesize_deterministic_drafts(
        card_id, title, approved_markdown, vlm_json, source_url=source_url, id_prefix=f"m2_{card_id[:12]}"
    )
    accepted, stats = filter_drafts(
        raw_drafts,
        existing_train_path=EXISTING_TRAIN_FILE,
        locked_eval_path=LOCKED_EVAL_FILE,
    )
    if accepted:
        STAGED_PAIRS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with STAGED_PAIRS_FILE.open("a", encoding="utf-8") as fh:
            for rec in accepted:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "stats": stats, "staged_pairs_file": str(STAGED_PAIRS_FILE), "sample_ids": [r["id"] for r in accepted]}


def build_mcp_server():
    """Create the FastMCP server instance when `fastmcp` is installed."""
    from fastmcp import FastMCP

    mcp = FastMCP("linkcode-vision-ingest-mcp")
    mcp.tool()(extract_image_dual_pass)
    mcp.tool()(check_card_conflicts)
    mcp.tool()(stage_extracted_card)
    mcp.tool()(generate_training_drafts)
    return mcp


if __name__ == "__main__":
    build_mcp_server().run()
