"""linkcode-ops-mcp — ADMIN-ONLY read, health probe, and handbook rollback MCP server.

SECURITY: Every tool fails closed unless `admin_token` matches `OPS_ADMIN_TOKEN`
via constant-time comparison. NEVER mount this server on public web endpoints.

Tools exposed:
- get_flagged_chats(admin_token, limit=50)
- get_eval_scorecard(admin_token, version=None)
- check_system_health(admin_token)
- rollback_handbook_version(admin_token, target_version)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import httpx
from fastmcp import FastMCP

from mcp_servers.common.db import (
    EVAL_REPORTS_DIR,
    KB_DIR,
    MANIFEST_PATH,
    TABLE_CHAT_LOGS,
    TABLE_EVAL_RUNS,
    TABLE_HANDBOOK_VERSIONS,
    get_ops_client,
    sha256_lf,
    verify_ops_token,
)
from mcp_servers.common.schemas import (
    EvalScorecard,
    EvalScorecardOutput,
    FlaggedChatItem,
    FlaggedChatsOutput,
    RollbackOutput,
    ServiceProbe,
    SystemHealthOutput,
)

mcp = FastMCP("linkcode-ops-mcp")


def _unauthorized_msg() -> str:
    if not os.getenv("OPS_ADMIN_TOKEN", "").strip():
        return "Unauthorized: OPS_ADMIN_TOKEN is not configured on the server (failing closed)."
    return "Unauthorized: invalid admin_token."


def get_flagged_chats_service(admin_token: str, limit: int = 50) -> FlaggedChatsOutput:
    if not verify_ops_token(admin_token):
        return FlaggedChatsOutput(authorized=False, source="unconfigured", message=_unauthorized_msg())

    safe_limit = max(1, min(200, int(limit)))
    client = get_ops_client()
    if client is None:
        return FlaggedChatsOutput(
            authorized=True,
            source="unconfigured",
            message="Supabase ops client is not configured yet (set SUPABASE_URL and SUPABASE_OPS_KEY).",
        )

    try:
        resp = (
            client.table(TABLE_CHAT_LOGS)
            .select("id, created_at, flag_reason, user_query_redacted, abstained, cited_ids")
            .eq("flagged", True)
            .order("created_at", desc=True)
            .limit(safe_limit)
            .execute()
        )
        rows = getattr(resp, "data", None) or []
        items = [
            FlaggedChatItem(
                id=str(r.get("id", "")),
                created_at=str(r.get("created_at")) if r.get("created_at") else None,
                reason=str(r.get("flag_reason") or "flagged"),
                user_query_redacted=str(r.get("user_query_redacted") or ""),
                abstained=bool(r.get("abstained", False)),
                cited_ids=list(r.get("cited_ids") or []),
            )
            for r in rows
        ]
        return FlaggedChatsOutput(authorized=True, source="supabase", count=len(items), items=items)
    except Exception as exc:
        return FlaggedChatsOutput(
            authorized=True,
            source="error",
            message=f"Could not fetch flagged chats ({exc.__class__.__name__}).",
        )


def get_eval_scorecard_service(admin_token: str, version: str | None = None) -> EvalScorecardOutput:
    if not verify_ops_token(admin_token):
        return EvalScorecardOutput(authorized=False, source="unconfigured", message=_unauthorized_msg())

    client = get_ops_client()
    if client is not None:
        try:
            q = client.table(TABLE_EVAL_RUNS).select("version, created_at, metrics")
            if version:
                q = q.eq("version", version.strip())
            resp = q.order("created_at", desc=True).limit(20).execute()
            rows = getattr(resp, "data", None) or []
            cards = [
                EvalScorecard(
                    version=str(r.get("version", "unknown")),
                    created_at=str(r.get("created_at")) if r.get("created_at") else None,
                    metrics=dict(r.get("metrics") or {}),
                )
                for r in rows
            ]
            return EvalScorecardOutput(authorized=True, source="supabase", scorecards=cards)
        except Exception as exc:
            return EvalScorecardOutput(
                authorized=True,
                source="error",
                message=f"Failed reading eval_runs from Supabase ({exc.__class__.__name__}).",
            )

    # Local fallback: scan evals/reports/*.json if present.
    if EVAL_REPORTS_DIR.exists():
        report_files = sorted(EVAL_REPORTS_DIR.glob("*.json"))
        scorecards: list[EvalScorecard] = []
        for rf in report_files:
            try:
                data = json.loads(rf.read_text(encoding="utf-8"))
                ver = str(data.get("version") or rf.stem)
                if version and ver != version.strip():
                    continue
                metrics = data.get("metrics", data)
                clean_metrics = {
                    str(k): v
                    for k, v in metrics.items()
                    if isinstance(v, (int, float, str))
                }
                scorecards.append(
                    EvalScorecard(
                        version=ver,
                        created_at=str(data.get("created_at")) if data.get("created_at") else None,
                        metrics=clean_metrics,
                        source_path=str(rf.relative_to(Path(_REPO_ROOT))),
                    )
                )
            except Exception:
                continue
        if scorecards:
            return EvalScorecardOutput(authorized=True, source="local_reports", scorecards=scorecards)

    return EvalScorecardOutput(
        authorized=True,
        source="unconfigured",
        scorecards=[],
        message="No eval_runs in Supabase and no local JSON reports found in evals/reports/ yet.",
    )


async def check_system_health_service(admin_token: str) -> SystemHealthOutput:
    if not verify_ops_token(admin_token):
        return SystemHealthOutput(
            authorized=False,
            overall_status="error",
            message=_unauthorized_msg(),
        )

    probes: list[ServiceProbe] = []

    # 1. Local KB manifest + LF-normalized SHA-256 integrity probe.
    try:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        cards = manifest.get("cards", [])
        mismatches = 0
        missing = 0
        for entry in cards:
            fp = KB_DIR / Path(entry["path"])
            if not fp.exists():
                missing += 1
                continue
            if sha256_lf(fp.read_text(encoding="utf-8")) != entry.get("sha256"):
                mismatches += 1
        if missing == 0 and mismatches == 0:
            probes.append(
                ServiceProbe(
                    name="knowledge_base_manifest",
                    status="ok",
                    detail=f"{len(cards)} cards verified ({manifest.get('handbook_version', 'unknown')}).",
                )
            )
        else:
            probes.append(
                ServiceProbe(
                    name="knowledge_base_manifest",
                    status="degraded",
                    detail=f"{len(cards)} listed, {missing} missing, {mismatches} hash mismatch(es).",
                )
            )
    except Exception as exc:
        probes.append(
            ServiceProbe(name="knowledge_base_manifest", status="error", detail=exc.__class__.__name__)
        )

    # 2. Ollama readiness probe.
    ollama_base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{ollama_base}/api/tags")
            resp.raise_for_status()
            models = [m.get("name", "") for m in (resp.json().get("models") or [])]
            probes.append(
                ServiceProbe(
                    name="ollama",
                    status="ok",
                    detail=f"Reachable ({len(models)} model(s) loaded).",
                )
            )
    except Exception as exc:
        probes.append(
            ServiceProbe(
                name="ollama",
                status="degraded",
                detail=f"Not reachable at {ollama_base} ({exc.__class__.__name__}).",
            )
        )

    # 3. Supabase ops client probe.
    sb_client = get_ops_client()
    if sb_client is None:
        probes.append(
            ServiceProbe(
                name="supabase_ops",
                status="unconfigured",
                detail="SUPABASE_URL / SUPABASE_OPS_KEY not set.",
            )
        )
    else:
        try:
            sb_client.table(TABLE_HANDBOOK_VERSIONS).select("version").limit(1).execute()
            probes.append(ServiceProbe(name="supabase_ops", status="ok", detail="Connected."))
        except Exception as exc:
            probes.append(
                ServiceProbe(name="supabase_ops", status="error", detail=exc.__class__.__name__)
            )

    statuses = {p.status for p in probes}
    if "error" in statuses:
        overall = "error"
    elif "degraded" in statuses or "unconfigured" in statuses:
        overall = "degraded"
    else:
        overall = "ok"

    return SystemHealthOutput(authorized=True, overall_status=overall, probes=probes)  # type: ignore[arg-type]


def rollback_handbook_version_service(admin_token: str, target_version: str) -> RollbackOutput:
    clean_target = (target_version or "").strip()
    if not verify_ops_token(admin_token):
        return RollbackOutput(
            authorized=False,
            success=False,
            storage_mode="rejected",
            target_version=clean_target,
            message=_unauthorized_msg(),
        )

    if not clean_target:
        return RollbackOutput(
            authorized=True,
            success=False,
            storage_mode="rejected",
            target_version=clean_target,
            message="target_version must not be empty.",
        )

    client = get_ops_client()
    if client is None:
        local_version = None
        if MANIFEST_PATH.exists():
            local_version = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")).get("handbook_version")
        return RollbackOutput(
            authorized=True,
            success=True,
            storage_mode="dry_run",
            target_version=clean_target,
            previous_version=local_version,
            message=(
                f"Rollback validated in dry_run mode (Supabase ops client not configured yet). "
                f"Target='{clean_target}', current_local='{local_version}'."
            ),
        )

    try:
        target_resp = (
            client.table(TABLE_HANDBOOK_VERSIONS)
            .select("version, is_active")
            .eq("version", clean_target)
            .limit(1)
            .execute()
        )
        target_rows = getattr(target_resp, "data", None) or []
        if not target_rows:
            return RollbackOutput(
                authorized=True,
                success=False,
                storage_mode="rejected",
                target_version=clean_target,
                message=f"Handbook version '{clean_target}' not found in {TABLE_HANDBOOK_VERSIONS}.",
            )

        active_resp = (
            client.table(TABLE_HANDBOOK_VERSIONS)
            .select("version")
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        active_rows = getattr(active_resp, "data", None) or []
        prev_version = str(active_rows[0]["version"]) if active_rows else None

        if prev_version == clean_target:
            return RollbackOutput(
                authorized=True,
                success=True,
                storage_mode="supabase",
                target_version=clean_target,
                previous_version=prev_version,
                message=f"Version '{clean_target}' is already active.",
            )

        if prev_version:
            client.table(TABLE_HANDBOOK_VERSIONS).update({"is_active": False}).eq(
                "version", prev_version
            ).execute()
        client.table(TABLE_HANDBOOK_VERSIONS).update({"is_active": True}).eq(
            "version", clean_target
        ).execute()

        return RollbackOutput(
            authorized=True,
            success=True,
            storage_mode="supabase",
            target_version=clean_target,
            previous_version=prev_version,
            message=f"Rolled back active handbook from '{prev_version}' to '{clean_target}'.",
        )
    except Exception as exc:
        return RollbackOutput(
            authorized=True,
            success=False,
            storage_mode="rejected",
            target_version=clean_target,
            message=f"Rollback failed ({exc.__class__.__name__}).",
        )


@mcp.tool()
def get_flagged_chats(admin_token: str, limit: int = 50) -> dict[str, Any]:
    """[ADMIN ONLY] Fetch flagged/abstained chats from chat_logs."""
    return get_flagged_chats_service(admin_token=admin_token, limit=limit).model_dump()


@mcp.tool()
def get_eval_scorecard(admin_token: str, version: str | None = None) -> dict[str, Any]:
    """[ADMIN ONLY] Fetch Locked 100-Q eval scorecards from Supabase or local evals/reports/."""
    return get_eval_scorecard_service(admin_token=admin_token, version=version).model_dump()


@mcp.tool()
async def check_system_health(admin_token: str) -> dict[str, Any]:
    """[ADMIN ONLY] Probe KB manifest SHA-256 integrity, local Ollama, and Supabase connectivity."""
    result = await check_system_health_service(admin_token=admin_token)
    return result.model_dump()


@mcp.tool()
def rollback_handbook_version(admin_token: str, target_version: str) -> dict[str, Any]:
    """[ADMIN ONLY] Roll back active handbook_versions pointer to a known version."""
    return rollback_handbook_version_service(
        admin_token=admin_token,
        target_version=target_version,
    ).model_dump()


if __name__ == "__main__":
    mcp.run()
