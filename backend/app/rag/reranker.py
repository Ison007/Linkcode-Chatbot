"""Optional Week 2-4 Cross-Encoder reranker (BAAI/bge-reranker-v2-m3) behind feature flag."""

from __future__ import annotations

import math

from backend.app.rag.chunker import KnowledgeChunk


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


class CrossEncoderReranker:
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3", enabled: bool = False) -> None:
        self.model_name = model_name
        self.enabled = enabled
        self._model = None

    def _load(self) -> None:
        if self._model is not None or not self.enabled:
            return
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(self.model_name)

    def rerank(
        self,
        query: str,
        candidates: list[KnowledgeChunk],
        *,
        min_prob: float = 0.35,
        top_k: int = 3,
    ) -> list[tuple[KnowledgeChunk, float]]:
        if not self.enabled or not candidates:
            return [(c, 1.0) for c in candidates[:top_k]]
        self._load()
        pairs = [(query, c.content) for c in candidates]
        raw_logits = self._model.predict(pairs)
        scored = [(c, _sigmoid(float(s))) for c, s in zip(candidates, raw_logits)]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        return [(c, p) for c, p in scored if p >= min_prob][:top_k]
