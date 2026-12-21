"""Scrub PII and remove exact + near-duplicate records from SFT JSONL files."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@(?!linkcode\.in\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
NON_OFFICIAL_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?)?(?!9604430489\b|7057336919\b|960-443-0489\b)[6-9]\d{9}(?!\d)"
)


def normalize_text(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text


def char_ngrams(text: str, n: int = 3) -> Counter[str]:
    cleaned = re.sub(r"[^a-z0-9 ]+", " ", normalize_text(text))
    cleaned = f" {cleaned} "
    return Counter(cleaned[i : i + n] for i in range(max(1, len(cleaned) - n + 1)))


def cosine_sim(c1: Counter[str], c2: Counter[str]) -> float:
    common = set(c1) & set(c2)
    if not common:
        return 0.0
    dot = sum(c1[k] * c2[k] for k in common)
    n1 = math.sqrt(sum(v * v for v in c1.values()))
    n2 = math.sqrt(sum(v * v for v in c2.values()))
    if n1 == 0.0 or n2 == 0.0:
        return 0.0
    return dot / (n1 * n2)


def last_user_turn(record: dict) -> str:
    users = [m["content"] for m in record.get("messages", []) if m.get("role") == "user"]
    return " || ".join(users)


def scrub_text(text: str) -> str:
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    text = NON_OFFICIAL_PHONE_RE.sub("[REDACTED_PHONE]", text)
    return text


def scrub_and_dedupe(input_path: Path, output_path: Path, sim_threshold: float = 0.93) -> dict:
    records = [json.loads(line) for line in input_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen_hashes: set[str] = set()
    kept: list[dict] = []
    kept_grams: list[Counter[str]] = []
    exact_dupes = 0
    near_dupes = 0

    for rec in records:
        for msg in rec.get("messages", []):
            msg["content"] = scrub_text(msg["content"])
        if "target_json" in rec and "reply" in rec["target_json"]:
            rec["target_json"]["reply"] = scrub_text(rec["target_json"]["reply"])

        q_text = last_user_turn(rec)
        h = hashlib.sha256(normalize_text(q_text).encode("utf-8")).hexdigest()
        if h in seen_hashes:
            exact_dupes += 1
            continue

        grams = char_ngrams(q_text)
        if any(cosine_sim(grams, prev) >= sim_threshold for prev in kept_grams):
            near_dupes += 1
            continue

        seen_hashes.add(h)
        kept.append(rec)
        kept_grams.append(grams)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + ("\n" if kept else ""),
        encoding="utf-8",
    )
    return {
        "input_count": len(records),
        "kept_count": len(kept),
        "exact_dupes_removed": exact_dupes,
        "near_dupes_removed": near_dupes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrub PII and deduplicate Linkcode SFT dataset.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threshold", type=float, default=0.93)
    args = parser.parse_args()
    stats = scrub_and_dedupe(args.input, args.output, args.threshold)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
