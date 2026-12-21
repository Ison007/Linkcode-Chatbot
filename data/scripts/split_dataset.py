"""Create deterministic stratified Train / Validation splits from audited Mode 1 SFT drafts."""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path


def stratified_split(
    input_path: Path,
    train_out: Path,
    val_out: Path,
    val_count: int = 50,
    seed: int = 42,
) -> dict:
    rows = [json.loads(line) for line in input_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    total = len(rows)
    if total <= val_count:
        raise ValueError(f"Dataset size ({total}) must exceed val_count ({val_count}).")

    by_cat: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_cat[row["category"]].append(row)

    rng = random.Random(seed)
    allocations: dict[str, int] = {}
    remainders: list[tuple[float, str]] = []
    allocated = 0

    for cat, items in sorted(by_cat.items()):
        rng.shuffle(items)
        exact = (len(items) / total) * val_count
        base = int(exact)
        allocations[cat] = base
        allocated += base
        remainders.append((exact - base, cat))

    for _, cat in sorted(remainders, reverse=True):
        if allocated >= val_count:
            break
        if allocations[cat] < len(by_cat[cat]):
            allocations[cat] += 1
            allocated += 1

    train_rows: list[dict] = []
    val_rows: list[dict] = []
    for cat, items in sorted(by_cat.items()):
        k = allocations[cat]
        val_rows.extend(items[:k])
        train_rows.extend(items[k:])

    rng.shuffle(train_rows)
    rng.shuffle(val_rows)

    train_out.parent.mkdir(parents=True, exist_ok=True)
    val_out.parent.mkdir(parents=True, exist_ok=True)
    train_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in train_rows) + "\n", encoding="utf-8")
    val_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in val_rows) + "\n", encoding="utf-8")

    return {
        "total": total,
        "train_count": len(train_rows),
        "val_count": len(val_rows),
        "val_per_category": allocations,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Stratified split for Linkcode Mode 1 SFT.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--train-out", type=Path, required=True)
    parser.add_argument("--val-out", type=Path, required=True)
    parser.add_argument("--val-count", type=int, default=50)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    stats = stratified_split(args.input, args.train_out, args.val_out, args.val_count, args.seed)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
