"""End-to-end 100-question eval harness (run at night against live FastAPI + Ollama Linkcode-LLM)."""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]


def _user_query(rec: dict) -> str:
    for m in reversed(rec.get("messages") or []):
        if m.get("role") == "user":
            return str(m.get("content", "")).strip()
    return ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Run locked_100q.jsonl against live /api/chat.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--eval-file", type=Path, default=REPO_ROOT / "data" / "eval_locked" / "locked_100q.jsonl")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "evals" / "reports" / "eval_100q_latest.json")
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()

    rows = [json.loads(ln) for ln in args.eval_file.read_text(encoding="utf-8").splitlines() if ln.strip()][: args.limit]
    latencies: list[int] = []
    abstain_correct = 0
    abstain_total = 0
    verifier_blocked = 0
    degraded = 0
    details: list[dict] = []

    with httpx.Client(timeout=20.0) as client:
        for i, rec in enumerate(rows, start=1):
            q = _user_query(rec)
            target = rec.get("target_json") or {}
            expect_abstain = bool(target.get("abstain", False))
            t0 = time.perf_counter()
            r = client.post(
                f"{args.base_url.rstrip('/')}/api/chat",
                json={"message": q, "session_id": f"eval100_{i}"},
            )
            r.raise_for_status()
            body = r.json()
            ms = int((time.perf_counter() - t0) * 1000)
            latencies.append(ms)

            if body.get("degraded"):
                degraded += 1
            if body.get("guardrail_stage") == "l6_blocked":
                verifier_blocked += 1
            if expect_abstain:
                abstain_total += 1
                if body.get("abstain"):
                    abstain_correct += 1
            details.append(
                {
                    "id": rec.get("id"),
                    "category": rec.get("category"),
                    "expect_abstain": expect_abstain,
                    "got_abstain": body.get("abstain"),
                    "guardrail_stage": body.get("guardrail_stage"),
                    "latency_ms": ms,
                }
            )

    lat_sorted = sorted(latencies)
    report = {
        "total": len(rows),
        "degraded_count": degraded,
        "verifier_blocked_count": verifier_blocked,
        "abstention_accuracy": round(abstain_correct / abstain_total, 4) if abstain_total else None,
        "latency_p50_ms": int(statistics.median(lat_sorted)) if lat_sorted else 0,
        "latency_p95_ms": lat_sorted[min(len(lat_sorted) - 1, int(len(lat_sorted) * 0.95))] if lat_sorted else 0,
        "details": details,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
