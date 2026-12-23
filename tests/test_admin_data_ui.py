"""Tests for 1-click Admin Data API (courses, batch timings, announcements, RAG hot-reload & fail-closed auth)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.guardrails.l5_llm_schema import LLMResponsePayload
from backend.app.guardrails.l6_post_verifier import verify_llm_output
from backend.app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_admin_data_routes_fail_closed_and_hot_reload(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    cfg = Settings(
        feature_enable_supabase=False,
        feature_enable_turnstile=False,
        fallback_catalog_path=tmp_path / "fallback-catalog.json",
    )
    kb_dir = cfg.knowledge_base_dir
    ov_file = kb_dir / "admin_overrides.json"
    course_md = kb_dir / "extracted_flyers" / "admin_course_java_fullstack.md"
    ann_md = kb_dir / "extracted_flyers" / "admin_announcement.md"

    # Snapshot pre-existing override if any so test leaves repo completely clean
    had_ov = ov_file.exists()
    orig_ov = ov_file.read_text(encoding="utf-8") if had_ov else None
    had_md = course_md.exists()
    orig_md = course_md.read_text(encoding="utf-8") if had_md else None

    try:
        with TestClient(create_app(cfg)) as client:
            monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
            assert client.get("/api/admin/data/courses").status_code == 503

            monkeypatch.setenv("ADMIN_API_TOKEN", "strong-admin-test-token-777")
            monkeypatch.setenv("OPS_ADMIN_TOKEN", "different-ops-token-666")
            assert client.get("/api/admin/data/courses", headers={"X-Admin-Token": "different-ops-token-666"}).status_code == 401

            hdr = {"X-Admin-Token": "strong-admin-test-token-777"}

            # 1. Integrations status works in local dev
            r_int = client.get("/api/admin/data/integrations-status", headers=hdr)
            assert r_int.status_code == 200
            assert r_int.json()["rag"]["kb_card_count"] == 17

            # 2. 1-click course batch timing + approved fee update
            r_upd = client.post(
                "/api/admin/data/courses/course_java_fullstack",
                headers=hdr,
                json={
                    "batch_timings": "Mon-Fri 7:00 PM - 9:00 PM IST",
                    "next_batch_date": "2027-02-01",
                    "approved_fee_inr": 35000,
                    "admin_notes": "Weekend doubt-clearing lab included.",
                },
            )
            assert r_upd.status_code == 200
            assert r_upd.json()["ok"] is True
            assert course_md.exists()

            # Verify Layer 6 allows admin-approved ₹35,000 while still blocking unapproved ₹12,000!
            md_text = course_md.read_text(encoding="utf-8")
            cards = {"flyer_admin_course_java_fullstack": md_text}
            ok_pay = LLMResponsePayload(
                reply="Java Full Stack approved fee is ₹35,000 for the upcoming batch.",
                cited_ids=["flyer_admin_course_java_fullstack"],
                abstain=False,
                action_hint="book_demo",
            )
            bad_pay = LLMResponsePayload(
                reply="Java Full Stack approved fee is ₹12,000 for the upcoming batch.",
                cited_ids=["flyer_admin_course_java_fullstack"],
                abstain=False,
                action_hint="book_demo",
            )
            assert verify_llm_output(ok_pay, cards).passed is True
            assert verify_llm_output(bad_pay, cards).passed is False

            # 3. Announcement publish & clear
            r_ann = client.post(
                "/api/admin/data/announcement",
                headers=hdr,
                json={"title": "Test Drive", "body": "Free weekend demo session on Saturday.", "effective_from": "2027-01-10"},
            )
            assert r_ann.status_code == 200 and ann_md.exists()
            r_clr = client.post("/api/admin/data/announcement/clear", headers=hdr)
            assert r_clr.status_code == 200 and not ann_md.exists()

            # 4. Sync Supabase RAG safely reports dry_run when disabled
            r_sync = client.post("/api/admin/data/sync-supabase-rag", headers=hdr, json={"compute_embeddings": False})
            assert r_sync.status_code == 200
            assert r_sync.json()["sync"]["mode"] == "dry_run_no_supabase"

            # 5. Reset removes override file cleanly and reloads RAG
            r_rst = client.post("/api/admin/data/courses/course_java_fullstack/reset", headers=hdr)
            assert r_rst.status_code == 200
            assert not course_md.exists()
    finally:
        if had_ov and orig_ov is not None:
            ov_file.write_text(orig_ov, encoding="utf-8")
        elif ov_file.exists():
            ov_file.unlink()
        if had_md and orig_md is not None:
            course_md.write_text(orig_md, encoding="utf-8")
        elif course_md.exists():
            course_md.unlink()
        if ann_md.exists():
            ann_md.unlink()
