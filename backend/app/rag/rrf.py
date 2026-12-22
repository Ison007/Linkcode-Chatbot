"""Reciprocal Rank Fusion (RRF): rank-based combination of BM25 and dense pgvector hits."""

from __future__ import annotations

from collections import defaultdict
from typing import TypeVar

T = TypeVar("T")


def reciprocal_rank_fusion(
    ranked_lists: list[list[str]],
    *,
    k: int = 60,
) -> list[tuple[str, float]]:
    """Fuse multiple ordered ID lists using sum(1 / (k + rank_1based))."""
    scores: dict[str, float] = defaultdict(float)
    for lst in ranked_lists:
        seen_in_list: set[str] = set()
        for rank, item_id in enumerate(lst, start=1):
            if item_id in seen_in_list:
                continue
            seen_in_list.add(item_id)
            scores[item_id] += 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
