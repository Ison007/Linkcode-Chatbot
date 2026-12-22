"""Hybrid RAG tests: manifest LF hashes, chunking, Hinglish synonyms, BM25 local retrieval, and RRF."""

from __future__ import annotations

import asyncio

from backend.app.config import Settings
from backend.app.rag.bm25_index import HybridBM25Index
from backend.app.rag.chunker import chunk_markdown_card
from backend.app.rag.ingestor import load_local_knowledge_base
from backend.app.rag.retriever import HybridRetriever
from backend.app.rag.rrf import reciprocal_rank_fusion
from backend.app.rag.synonyms import expand_query_tokens


def test_manifest_lf_hashes_and_17_cards() -> None:
    cfg = Settings()
    manifest, chunks = load_local_knowledge_base(cfg.knowledge_base_dir, verify_hashes=True)
    assert manifest["handbook_version"] == "v1.0.0-linkcode-web-only"
    assert len(manifest["cards"]) == 17
    assert len(chunks) >= 17


def test_chunker_preserves_markdown_tables() -> None:
    md = (
        "# Sample Card\n\n"
        "## Fee Table\n"
        "| Course | Duration |\n"
        "| --- | --- |\n"
        "| Java Full Stack | 4-6 Months |\n"
        "| Digital Marketing | 3-5 Months |\n"
    )
    chunks = chunk_markdown_card("test_tbl", "Sample Card", md, source_urls=["https://www.linkcode.in/"])
    assert any("| Java Full Stack | 4-6 Months |" in c.content and "| Digital Marketing | 3-5 Months |" in c.content for c in chunks)


def test_hinglish_synonym_expansion() -> None:
    tokens = expand_query_tokens("java fullstack kitne mahine ka hai?")
    assert "duration" in tokens or "months" in tokens


def test_rrf_fusion_prefers_shared_top_hit() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "a", "d"]], k=60)
    top_ids = [uid for uid, _ in fused[:2]]
    assert set(top_ids) == {"a", "b"}


def test_bm25_hits_expected_cards_on_real_kb() -> None:
    cfg = Settings(feature_enable_supabase=False, feature_enable_reranker=False)
    _, chunks = load_local_knowledge_base(cfg.knowledge_base_dir, verify_hashes=True)
    idx = HybridBM25Index(chunks)
    retriever = HybridRetriever(cfg, idx)

    r_dm = asyncio.run(retriever.retrieve("Digital Marketing course duration"))
    assert r_dm.passed_cutoff is True
    assert any(c.card_id == "course_digital_marketing" for c in r_dm.chunks)

    r_cyb = asyncio.run(retriever.retrieve("Cyber Security course syllabus LinkCode"))
    assert r_cyb.passed_cutoff is True
    assert any(c.card_id == "course_cyber_security" for c in r_cyb.chunks)

    r_loc = asyncio.run(retriever.retrieve("Where is LinkCode JM Road Pune address contact?"))
    assert r_loc.passed_cutoff is True
    assert any(c.card_id == "policy_about_and_contact" for c in r_loc.chunks)
