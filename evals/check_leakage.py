"""Train <-> Locked-100Q Eval leakage gate (exact + char 5-gram cosine similarity < 0.85).

Checks:
  • data/training/mode1_sft/train.jsonl
  • data/training/mode1_sft/val.jsonl
  • data/training/mode2_auto_drafts/staged_pairs.jsonl (if non-empty)
Exits non-zero if any training prompt matches or near-duplicates locked_100q.jsonl.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _extract_user_query(rec: dict) -> str:
    msgs = rec.get("messages") or []
    for m in reversed(msgs):
        if m.get("role") == "user":
            return str(m.get("content", "")).strip()
    return ""


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", text.lower())).strip()


def _char_ngrams(text: str, n: int = 5) -> Counter[str]:
    t = f"  {text}  "
    if len(t) < n:
        return Counter([t])
    return Counter(t[i : i + n] for i in range(len(t) - n + 1))


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    num = sum(a[k] * b[k] for k in common)
    den = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return num / den if den else 0.0


def _load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def check_file_against_eval(
    candidate_path: Path,
    eval_norms: list[tuple[str, str, Counter[str]]],
    *,
    threshold: float = 0.85,
) -> dict:
    rows = _load_jsonl(candidate_path)
    exact_hits = []
    near_hits = []
    max_sim = 0.0

    eval_exact = {norm: eid for eid, norm, _ in eval_norms}
    for rec in rows:
        q = _norm(_extract_user_query(rec))
        if not q:
            continue
        if q in eval_exact:
            exact_hits.append({"train_id": rec.get("id"), "eval_id": eval_exact[q], "sim": 1.0})
            max_sim = 1.0
            continue
        qg = _char_ngrams(q)
        for eid, _enorm, eg in eval_norms:
            sim = _cosine(qg, eg)
            if sim > max_sim:
                max_sim = sim
            if sim >= threshold:
                near_hits.append({"train_id": rec.get("id"), "eval_id": eid, "sim": round(sim, 4)})
                break

    return {
        "file": str(candidate_path),
        "rows": len(rows),
        "max_similarity": round(max_sim, 4),
        "exact_hits": len(exact_hits),
        "near_hits": len(near_hits),
        "sample_hits": (exact_hits + near_hits)[:5],
        "passed": len(exact_hits) == 0 and len(near_hits) == 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify zero leakage into locked_100q.jsonl")
    parser.add_argument("--locked-eval", type=Path, default=REPO_ROOT / "data" / "eval_locked" / "locked_100q.jsonl")
    parser.add_argument("--threshold", type=float, default=0.85)
    parser.add_argument(
        "--inputs",
        nargs="*",
        type=Path,
        default=[
            REPO_ROOT / "data" / "training" / "mode1_sft" / "train.jsonl",
            REPO_ROOT / "data" / "training" / "mode1_sft" / "val.jsonl",
            REPO_ROOT / "data" / "training" / "mode2_auto_drafts" / "staged_pairs.jsonl",
        ],
    )
    args = parser.parse_args()

    eval_rows = _load_jsonl(args.locked_eval)
    eval_norms = []
    for rec in eval_rows:
        q = _norm(_extract_user_query(rec))
        eval_norms.append((str(rec.get("id")), q, _char_ngrams(q)))

    results = [check_file_against_eval(p, eval_norms, threshold=args.threshold) for p in args.inputs]
    report = {
        "locked_eval": str(args.locked_eval),
        "eval_rows": len(eval_rows),
        "threshold": args.threshold,
        "results": results,
        "all_passed": all(r["passed"] for r in results),
    }
    print(json.dumps(report, indent=2))
    if not report["all_passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
