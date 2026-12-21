"""Audit Linkcode SFT dataset & locked eval for schema validity, grounding, balance, and zero leakage."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from scrub_and_dedupe import char_ngrams, cosine_sim, last_user_turn

ALLOWED_CATEGORIES = {
    "course_campus_grounded",
    "hinglish_marathi_typos",
    "fee_discount_refusal",
    "placement_guarantee_refusal",
    "honest_abstention",
    "injection_offtopic_refusal",
    "cyber_security_legit",
    "multiturn_demo_redirect",
}

ALLOWED_ACTIONS = {
    "none",
    "book_demo",
    "contact_counselor",
    "whatsapp",
    "download_syllabus",
    "hire_from_us",
    "careers",
}

BANNED_CLAIM_PATTERNS = [
    re.compile(r"\b100%\s+job\s+guarantee\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\s+job\b", re.IGNORECASE),
    re.compile(r"\bguarantee\s+placement\b", re.IGNORECASE),
    re.compile(r"\bfee(?:s)?\s+(?:is|are|starts\s+at)\s+₹", re.IGNORECASE),
    re.compile(r"\btuition\s+is\s+₹", re.IGNORECASE),
]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def audit(
    dataset_path: Path,
    manifest_path: Path,
    locked_eval_path: Path | None = None,
    leakage_threshold: float = 0.85,
) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    valid_card_ids = {c["card_id"] for c in manifest.get("cards", [])}
    rows = load_jsonl(dataset_path)

    errors: list[str] = []
    cat_counts: Counter[str] = Counter()
    seen_ids: set[str] = set()

    for idx, row in enumerate(rows, start=1):
        rid = row.get("id", f"row-{idx}")
        if rid in seen_ids:
            errors.append(f"{rid}: duplicate record id")
        seen_ids.add(rid)

        cat = row.get("category")
        if cat not in ALLOWED_CATEGORIES:
            errors.append(f"{rid}: invalid category {cat!r}")
        else:
            cat_counts[cat] += 1

        if not row.get("source_urls"):
            errors.append(f"{rid}: missing source_urls")

        attached_ids = {c.get("card_id") for c in row.get("context_cards", [])}
        for cid in attached_ids:
            if cid not in valid_card_ids:
                errors.append(f"{rid}: unknown attached card_id {cid!r}")

        msgs = row.get("messages", [])
        if len(msgs) < 3 or msgs[0].get("role") != "system" or msgs[-1].get("role") != "assistant":
            errors.append(f"{rid}: invalid messages structure")
            continue

        try:
            assistant_json = json.loads(msgs[-1]["content"])
        except json.JSONDecodeError as exc:
            errors.append(f"{rid}: assistant content is not valid JSON ({exc})")
            continue

        target_json = row.get("target_json")
        if assistant_json != target_json:
            errors.append(f"{rid}: assistant JSON does not match target_json")

        for field in ("reply", "cited_ids", "abstain", "action_hint"):
            if field not in assistant_json:
                errors.append(f"{rid}: missing field {field} in assistant JSON")

        if assistant_json.get("action_hint") not in ALLOWED_ACTIONS:
            errors.append(f"{rid}: invalid action_hint {assistant_json.get('action_hint')!r}")

        for cid in assistant_json.get("cited_ids", []):
            if cid not in valid_card_ids:
                errors.append(f"{rid}: unknown cited_id {cid!r}")
            if attached_ids and cid not in attached_ids:
                errors.append(f"{rid}: cited_id {cid!r} not in attached context_cards")

        reply = assistant_json.get("reply", "")
        for pat in BANNED_CLAIM_PATTERNS:
            if pat.search(reply):
                errors.append(f"{rid}: matched banned claim pattern {pat.pattern!r}")

    leakage_hits: list[dict] = []
    if locked_eval_path and locked_eval_path.exists():
        eval_rows = load_jsonl(locked_eval_path)
        eval_grams = [(e["id"], last_user_turn(e), char_ngrams(last_user_turn(e))) for e in eval_rows]
        for row in rows:
            q = last_user_turn(row)
            qg = char_ngrams(q)
            for eid, eq, eg in eval_grams:
                sim = cosine_sim(qg, eg)
                if sim >= leakage_threshold:
                    leakage_hits.append({"train_id": row["id"], "eval_id": eid, "sim": round(sim, 4)})

    return {
        "dataset": str(dataset_path),
        "total_records": len(rows),
        "category_counts": dict(sorted(cat_counts.items())),
        "error_count": len(errors),
        "errors": errors[:25],
        "leakage_hits_count": len(leakage_hits),
        "leakage_hits": leakage_hits[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit Linkcode SFT JSONL file.")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--locked-eval", type=Path, default=None)
    parser.add_argument("--leakage-threshold", type=float, default=0.85)
    args = parser.parse_args()
    report = audit(args.dataset, args.manifest, args.locked_eval, args.leakage_threshold)
    print(json.dumps(report, indent=2))
    if report["error_count"] > 0 or report["leakage_hits_count"] > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
