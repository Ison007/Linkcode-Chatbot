"""Fast CPU BM25-local RAG baseline evaluator on data/eval_locked/locked_100q.jsonl.

Measures Recall@1, Recall@3, Recall@5, and MRR (card-level hit rate) without pulling BGE-M3.
Note: Injection/off-topic refusal rows without expected cited_ids are reported separately.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.config import settings
from backend.app.rag.bm25_index import HybridBM25Index
from backend.app.rag.ingestor import load_local_knowledge_base


def _load_jsonl(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _user_query(rec: dict) -> str:
    for m in reversed(rec.get("messages") or []):
        if m.get("role") == "user":
            return str(m.get("content", "")).strip()
    return ""


def main() -> None:
    eval_path = REPO_ROOT / "data" / "eval_locked" / "locked_100q.jsonl"
    out_path = REPO_ROOT / "evals" / "reports" / "rag_bm25_baseline.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    manifest, chunks = load_local_knowledge_base(settings.knowledge_base_dir, verify_hashes=True)
    idx = HybridBM25Index(chunks)
    rows = _load_jsonl(eval_path)

    scored = 0
    skipped_no_target_card = 0
    hits_at_1 = 0
    hits_at_3 = 0
    hits_at_5 = 0
    mrr_sum = 0.0
    per_cat: dict[str, dict[str, float]] = defaultdict(lambda: {"n": 0, "r5": 0, "mrr": 0.0})
    misses: list[dict] = []

    for rec in rows:
        target = rec.get("target_json") or {}
        expected_cards = {cid for cid in (target.get("cited_ids") or []) if cid}
        if not expected_cards:
            expected_cards = {c.get("card_id") for c in (rec.get("context_cards") or []) if c.get("card_id")}
        # Skip pure injection/off-topic rows that aren't card-retrieval questions
        if rec.get("category") == "injection_offtopic_refusal" or not expected_cards:
            skipped_no_target_card += 1
            continue

        q = _user_query(rec)
        raw_hits = idx.search(q, top_k=20)
        # Deduplicate ranked cards while preserving rank order
        ranked_cards: list[str] = []
        for ch, _sc in raw_hits:
            if ch.card_id not in ranked_cards:
                ranked_cards.append(ch.card_id)
            if len(ranked_cards) >= 5:
                break

        scored += 1
        cat = str(rec.get("category", "unknown"))
        per_cat[cat]["n"] += 1

        rank = None
        for i, cid in enumerate(ranked_cards, start=1):
            if cid in expected_cards:
                rank = i
                break

        if rank is not None:
            if rank <= 1:
                hits_at_1 += 1
            if rank <= 3:
                hits_at_3 += 1
            if rank <= 5:
                hits_at_5 += 1
                per_cat[cat]["r5"] += 1
            rr = 1.0 / rank
            mrr_sum += rr
            per_cat[cat]["mrr"] += rr
        else:
            misses.append(
                {
                    "id": rec.get("id"),
                    "category": cat,
                    "query": q[:120],
                    "expected": sorted(expected_cards),
                    "got_top5": ranked_cards,
                }
            )

    summary = {
        "mode": "bm25_local",
        "bm25_engine": idx.backend_name,
        "handbook_version": manifest.get("handbook_version"),
        "chunk_count": len(chunks),
        "scored_rows": scored,
        "skipped_refusal_rows": skipped_no_target_card,
        "recall_at_1": round(hits_at_1 / scored, 4) if scored else 0.0,
        "recall_at_3": round(hits_at_3 / scored, 4) if scored else 0.0,
        "recall_at_5": round(hits_at_5 / scored, 4) if scored else 0.0,
        "mrr": round(mrr_sum / scored, 4) if scored else 0.0,
        "by_category": {
            cat: {
                "n": int(st["n"]),
                "recall_at_5": round(st["r5"] / st["n"], 4) if st["n"] else 0.0,
                "mrr": round(st["mrr"] / st["n"], 4) if st["n"] else 0.0,
            }
            for cat, st in sorted(per_cat.items())
        },
        "sample_misses": misses[:10],
    }
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
