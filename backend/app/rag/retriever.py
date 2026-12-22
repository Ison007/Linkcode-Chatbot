"""Unified Hybrid RAG Retriever: BM25 (Top 15) + Supabase pgvector (Top 15) -> RRF (k=60) -> optional Reranker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from backend.app.config import Settings
from backend.app.rag.bm25_index import HybridBM25Index
from backend.app.rag.chunker import KnowledgeChunk
from backend.app.rag.embedder import BGEM3Embedder
from backend.app.rag.reranker import CrossEncoderReranker
from backend.app.rag.rrf import reciprocal_rank_fusion


@dataclass(frozen=True)
class RetrievalResult:
    chunks: list[KnowledgeChunk]
    scores: dict[str, float]
    bm25_hit_count: int
    dense_hit_count: int
    top_bm25_score: float
    passed_cutoff: bool
    mode: str  # "hybrid" or "bm25_local"


class HybridRetriever:
    def __init__(
        self,
        settings: Settings,
        bm25_index: HybridBM25Index,
        *,
        embedder: BGEM3Embedder | None = None,
        reranker: CrossEncoderReranker | None = None,
    ) -> None:
        self.settings = settings
        self.bm25_index = bm25_index
        self.embedder = embedder or BGEM3Embedder(settings.ollama_base_url, settings.ollama_embed_model)
        self.reranker = reranker or CrossEncoderReranker(enabled=settings.feature_enable_reranker)
        self._chunk_map = {c.chunk_uid: c for c in bm25_index.chunks}

    async def _dense_search_supabase(self, query: str) -> list[tuple[KnowledgeChunk, float]]:
        if not self.settings.supabase_configured:
            return []
        q_vec = await self.embedder.embed_query(query)
        if not q_vec:
            return []
        headers = {
            "apikey": self.settings.supabase_service_role_key,
            "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.post(
                    f"{self.settings.supabase_url.rstrip('/')}/rest/v1/rpc/match_active_chunks",
                    headers=headers,
                    json={
                        "query_embedding": q_vec,
                        "match_count": self.settings.rag_top_k_dense,
                        "min_similarity": 0.15,
                    },
                )
                r.raise_for_status()
                rows: list[dict[str, Any]] = r.json()
        except (httpx.HTTPError, ValueError):
            return []

        results: list[tuple[KnowledgeChunk, float]] = []
        for row in rows:
            c = KnowledgeChunk(
                chunk_uid=row["chunk_uid"],
                card_id=row["card_id"],
                title=row["title"],
                section=row["section"],
                content=row["content"],
                source_urls=list(row.get("source_urls") or []),
                effective_date=str((row.get("metadata") or {}).get("effective_date", "2026-12-21")),
                content_sha256="",
                metadata=row.get("metadata") or {},
            )
            results.append((c, float(row.get("similarity", 0.0))))
        return results

    async def retrieve(self, query: str, *, top_k: int | None = None) -> RetrievalResult:
        final_k = top_k or self.settings.rag_final_top_k
        bm25_hits = self.bm25_index.search(query, top_k=self.settings.rag_top_k_bm25)
        dense_hits = await self._dense_search_supabase(query)

        top_bm25 = bm25_hits[0][1] if bm25_hits else 0.0
        bm25_ids = [c.chunk_uid for c, _ in bm25_hits]
        dense_ids = [c.chunk_uid for c, _ in dense_hits]

        lookup: dict[str, KnowledgeChunk] = dict(self._chunk_map)
        for c, _ in dense_hits:
            lookup[c.chunk_uid] = c

        fused = reciprocal_rank_fusion([bm25_ids, dense_ids] if dense_ids else [bm25_ids], k=self.settings.rag_rrf_k)
        candidates = [lookup[uid] for uid, _ in fused if uid in lookup][:15]
        score_map = {uid: round(sc, 6) for uid, sc in fused[:15]}

        if self.reranker.enabled and candidates:
            reranked = self.reranker.rerank(
                query,
                candidates,
                min_prob=self.settings.rag_min_rerank_prob,
                top_k=final_k,
            )
            chosen = [c for c, _ in reranked]
            score_map = {c.chunk_uid: round(p, 6) for c, p in reranked}
            passed = bool(chosen)
        else:
            # Deduplicate by card_id when selecting top cards so LLM sees diverse relevant cards
            chosen: list[KnowledgeChunk] = []
            seen_cards: set[str] = set()
            for c in candidates:
                if c.card_id not in seen_cards:
                    chosen.append(c)
                    seen_cards.add(c.card_id)
                if len(chosen) >= final_k:
                    break
            passed = bool(chosen) and (bool(dense_hits) or top_bm25 >= self.settings.rag_min_bm25_score)

        return RetrievalResult(
            chunks=chosen if passed else [],
            scores=score_map,
            bm25_hit_count=len(bm25_hits),
            dense_hit_count=len(dense_hits),
            top_bm25_score=round(top_bm25, 4),
            passed_cutoff=passed,
            mode="hybrid" if dense_hits else "bm25_local",
        )
