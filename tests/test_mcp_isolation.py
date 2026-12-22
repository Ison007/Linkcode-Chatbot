"""Comprehensive integration & isolation tests for ALL 5 Linkcode MCP servers.

Covers:
  1. Public MCPs (knowledge, scheduling, leads): read/append-only scope, zero admin/delete tools.
  2. Admin-only MCPs (ops, vision_ingest): fail closed on missing/placeholder/wrong tokens.
  3. public_mcp_bridge.py never imports ops_mcp or vision_ingest_mcp.
  4. Schema alignment, Cal.com v2 slot parser, spaced phone PII scrubber, Ops local scorecard.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.mcp_client.public_mcp_bridge import (
    ADMIN_ONLY_MCP_SERVERS,
    DEFERRED_MCP_SERVERS,
    IMPLEMENTED_MCP_SERVERS,
    PUBLIC_MCP_SERVERS,
)
from mcp_servers.common.db import clear_client_caches, verify_ops_token
from mcp_servers.common.schemas import CallbackLeadInput, UnansweredTopicInput
from mcp_servers.linkcode_knowledge_mcp.server import (
    get_card_service,
    list_active_courses_service,
    search_hybrid_cards_service,
)
from mcp_servers.linkcode_leads_mcp.server import (
    create_callback_request_service,
    log_unanswered_topic_service,
)
from mcp_servers.linkcode_leads_mcp.validators import scrub_pii
from mcp_servers.linkcode_ops_mcp.server import (
    check_system_health_service,
    get_eval_scorecard_service,
    get_flagged_chats_service,
    rollback_handbook_version_service,
)
from mcp_servers.linkcode_scheduling_mcp.calcom_client import _parse_calcom_slots, get_official_booking_info
from mcp_servers.linkcode_vision_ingest_mcp.auth import resolve_safe_flyer_path, verify_admin_token

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_all_five_mcp_servers_registered_and_isolated() -> None:
    assert PUBLIC_MCP_SERVERS == (
        "linkcode_knowledge_mcp",
        "linkcode_scheduling_mcp",
        "linkcode_leads_mcp",
    )
    assert ADMIN_ONLY_MCP_SERVERS == (
        "linkcode_ops_mcp",
        "linkcode_vision_ingest_mcp",
    )
    assert set(IMPLEMENTED_MCP_SERVERS) == set(PUBLIC_MCP_SERVERS) | set(ADMIN_ONLY_MCP_SERVERS)
    assert DEFERRED_MCP_SERVERS == ()

    # Ensure public_mcp_bridge.py never imports admin-only MCP modules
    bridge_src = (REPO_ROOT / "backend" / "app" / "mcp_client" / "public_mcp_bridge.py").read_text(encoding="utf-8")
    assert "from mcp_servers.linkcode_ops_mcp" not in bridge_src
    assert "from mcp_servers.linkcode_vision_ingest_mcp" not in bridge_src


def test_knowledge_mcp_courses_and_missing_info_boundary() -> None:
    courses = list_active_courses_service()
    assert courses.count == 12
    assert courses.handbook_version == "v1.0.0-linkcode-web-only"

    dm = get_card_service("course_digital_marketing", expected_type="course")
    assert dm.found is True and dm.syllabus_pdf_url is None

    cyb = get_card_service("course_cyber_security", expected_type="course")
    assert cyb.found is True

    # Fee query triggers missing-info boundary policy card & abstain_hint
    fee_res = search_hybrid_cards_service("Java Full Stack fees kitna hai?", top_k=5)
    assert fee_res.abstain_hint is True
    assert fee_res.policy_notice is not None
    assert any(h.card_id == "policy_missing_info_boundaries" for h in fee_res.results)


def test_scheduling_mcp_v2_parser_and_booking_info() -> None:
    sample_v2 = {
        "data": {
            "2026-12-22": [
                {"start": "2026-12-22T05:30:00Z", "end": "2026-12-22T06:00:00Z"},
                {"start": "2026-12-22T10:00:00Z"},
            ]
        }
    }
    slots = _parse_calcom_slots(sample_v2, booking_url="https://cal.com/linkcode-pune/free-demo")
    assert len(slots) == 2
    assert slots[0].start_utc == "2026-12-22T05:30:00Z"

    info = get_official_booking_info()
    assert "+91 9604430489" in info.phones
    assert info.email == "info@linkcode.in"


def test_leads_mcp_dpdp_validation_and_spaced_phone_scrubber() -> None:
    scrubbed = scrub_pii("Call me on +91 98765 43210 or 98765-43210, email me@gmail.com. Official: +91 9604430489 info@linkcode.in")
    assert "[REDACTED_PHONE]" in scrubbed
    assert "98765" not in scrubbed
    assert "[REDACTED_EMAIL]" in scrubbed
    assert "9604430489" in scrubbed
    assert "info@linkcode.in" in scrubbed

    bad = create_callback_request_service(
        CallbackLeadInput(name="Om", phone="1234567890", age_18_plus=False, dpdp_consent=False)
    )
    assert bad.accepted is False and bad.storage_mode == "rejected"
    assert len(bad.errors) >= 3

    good = create_callback_request_service(
        CallbackLeadInput(name="Om Test", phone="+919876543210", age_18_plus=True, dpdp_consent=True)
    )
    assert good.accepted is True and good.reference_id is not None

    topic = log_unanswered_topic_service(
        UnansweredTopicInput(topic_summary="Ask fee for 98765 43210 and test@gmail.com")
    )
    assert topic.logged is True
    assert "98765" not in topic.scrubbed_summary
    assert "test@gmail.com" not in topic.scrubbed_summary


def test_vision_mcp_fails_closed_and_blocks_traversal(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
    with pytest.raises(PermissionError):
        verify_admin_token("anything")

    monkeypatch.setenv("ADMIN_API_TOKEN", "change-me-admin-token-for-vision-ingest")
    with pytest.raises(PermissionError):
        verify_admin_token("change-me-admin-token-for-vision-ingest")

    monkeypatch.setenv("ADMIN_API_TOKEN", "real-strong-vision-token-999")
    with pytest.raises(PermissionError):
        verify_admin_token("wrong-token")
    verify_admin_token("real-strong-vision-token-999")

    for bad in ("../secret.env", "..\\secret.env", "/etc/passwd", "sub/file.png", ""):
        with pytest.raises(ValueError):
            resolve_safe_flyer_path(bad, tmp_path)
    assert resolve_safe_flyer_path("flyer_01.png", tmp_path).parent == tmp_path.resolve()


@pytest.mark.asyncio
async def test_ops_mcp_fails_closed_and_reads_local_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_client_caches()
    monkeypatch.delenv("OPS_ADMIN_TOKEN", raising=False)
    assert verify_ops_token("anything") is False
    assert get_flagged_chats_service("anything").authorized is False

    monkeypatch.setenv("OPS_ADMIN_TOKEN", "change-me-ops-token-for-admin-mcp")
    assert verify_ops_token("change-me-ops-token-for-admin-mcp") is False

    monkeypatch.setenv("OPS_ADMIN_TOKEN", "real-strong-ops-token-888")
    assert get_flagged_chats_service("wrong").authorized is False
    health = await check_system_health_service("real-strong-ops-token-888")
    assert health.authorized is True
    kb_probe = next(p for p in health.probes if p.name == "knowledge_base_manifest")
    assert kb_probe.status == "ok"

    scorecard = get_eval_scorecard_service("real-strong-ops-token-888")
    assert scorecard.authorized is True
    assert scorecard.source == "local_reports"
    assert len(scorecard.scorecards) >= 1

    rb = rollback_handbook_version_service("real-strong-ops-token-888", "v1.0.0-linkcode-web-only")
    assert rb.authorized is True and rb.success is True and rb.storage_mode == "dry_run"


def test_fastapi_public_and_admin_mcp_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = Settings(feature_enable_supabase=False, feature_enable_turnstile=False)
    with TestClient(create_app(cfg)) as client:
        # Public Knowledge & Scheduling routes
        r_courses = client.get("/api/courses")
        assert r_courses.status_code == 200 and r_courses.json()["count"] == 12
        r_course = client.get("/api/courses/course_digital_marketing")
        assert r_course.status_code == 200 and r_course.json()["found"] is True
        r_book = client.get("/api/booking-info")
        assert r_book.status_code == 200 and r_book.json()["configured"] is True

        # Admin Vision MCP routes fail closed
        monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
        assert client.get("/api/admin/vision/queue").status_code == 503
        monkeypatch.setenv("ADMIN_API_TOKEN", "real-strong-vision-token-999")
        assert client.get("/api/admin/vision/queue", headers={"X-Admin-Token": "wrong"}).status_code == 401
        r_sum = client.get("/api/admin/vision/ops-summary", headers={"X-Admin-Token": "real-strong-vision-token-999"})
        assert r_sum.status_code == 200
        assert len(r_sum.json()["bridge"]["implemented_mcp_servers"]) == 5

        # Admin Ops MCP routes fail closed & use X-Ops-Token (separate from Vision token!)
        monkeypatch.delenv("OPS_ADMIN_TOKEN", raising=False)
        assert client.get("/api/admin/ops/system-health").status_code == 503
        monkeypatch.setenv("OPS_ADMIN_TOKEN", "real-strong-ops-token-888")
        assert client.get("/api/admin/ops/system-health", headers={"X-Ops-Token": "real-strong-vision-token-999"}).status_code == 401
        r_health = client.get("/api/admin/ops/system-health", headers={"X-Ops-Token": "real-strong-ops-token-888"})
        assert r_health.status_code == 200 and r_health.json()["authorized"] is True
        r_eval = client.get("/api/admin/ops/eval-scorecard", headers={"X-Ops-Token": "real-strong-ops-token-888"})
        assert r_eval.status_code == 200 and r_eval.json()["source"] == "local_reports"
        r_flag = client.get("/api/admin/ops/flagged-chats", headers={"X-Ops-Token": "real-strong-ops-token-888"})
        assert r_flag.status_code == 200 and r_flag.json()["authorized"] is True
