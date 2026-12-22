"""linkcode-knowledge-mcp — Public, strictly read-only RAG & KB MCP server.

Uses rank_bm25 when installed, else built-in exact pure-Python Okapi BM25 fallback.
Also picks up human-approved Mode 2 flyers stored in data/knowledge_base/extracted_flyers/*.md.

Tools exposed (NO writes, NO deletes, NO leads/chat_logs access, NO raw SQL):
- list_active_courses()
- search_hybrid_cards(query, top_k=5)
- get_course_details(card_id)
- get_policy_card(card_id)
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from rank_bm25 import BM25Okapi  # type: ignore
except ImportError:
    BM25Okapi = None

from mcp_servers.common.db import (
    KB_DIR,
    MANIFEST_PATH,
    RPC_MATCH_CHUNKS,
    get_knowledge_client,
    sha256_lf,
)
from mcp_servers.common.fastmcp_compat import create_mcp
from mcp_servers.common.schemas import (
    CardDetailOutput,
    CourseSummary,
    ListCoursesOutput,
    SearchHit,
    SearchKnowledgeInput,
    SearchKnowledgeOutput,
)

mcp = create_mcp("linkcode-knowledge-mcp")

_TOKEN_RE = re.compile(r"[a-z0-9+]+")
_PDF_URL_RE = re.compile(r"(?:Syllabus PDF|Downloadable Syllabus PDF):\s*(https://\S+?\.pdf)", re.IGNORECASE)
_DURATION_RE = re.compile(r"^-\s*Course Duration:\s*(.+)$", re.MULTILINE | re.IGNORECASE)
_MODES_RE = re.compile(r"^-\s*Learning Modes?:\s*(.+)$", re.MULTILINE | re.IGNORECASE)

_SYNONYM_MAP: dict[str, list[str]] = {
    "fee": ["fees", "tuition", "pricing", "discount", "emi"],
    "fees": ["fees", "tuition", "pricing", "discount", "emi"],
    "cost": ["fees", "tuition", "pricing", "discount", "emi"],
    "price": ["fees", "tuition", "pricing", "discount", "emi"],
    "kitna": ["fees", "duration"],
    "kitni": ["fees", "duration"],
    "paisa": ["fees", "tuition", "emi"],
    "discount": ["discounts", "scholarship", "emi", "fees"],
    "scholarship": ["discounts", "scholarship", "emi", "fees"],
    "emi": ["emi", "installment", "fees"],
    "refund": ["refund", "cancellation", "privacy", "terms"],
    "batch": ["batch", "start", "dates", "timings", "upcoming"],
    "timing": ["timings", "batch", "start", "dates"],
    "timings": ["timings", "batch", "start", "dates"],
    "kab": ["batch", "start", "dates", "timings", "duration"],
    "kaha": ["address", "jm", "road", "shivajinagar", "pune", "contact"],
    "address": ["address", "jm", "road", "shivajinagar", "pune", "barve", "contact"],
    "location": ["address", "jm", "road", "shivajinagar", "pune", "contact"],
    "stck": ["stack", "mern", "mean"],
    "devlopmnt": ["development"],
    "pythn": ["python"],
    "cybersecurity": ["cyber", "security"],
    "job": ["placement", "assistance", "guarantee", "package", "lpa"],
    "guarantee": ["guarantee", "placement", "assistance", "unconditional"],
    "salary": ["package", "lpa", "placement", "compensation"],
    "placement": ["placement", "assistance", "lpa", "partner", "hiring"],
    "syllabus": ["syllabus", "pdf", "download", "curriculum", "modules"],
}

_MISSING_INFO_TRIGGER_TOKENS = {
    "fee", "fees", "cost", "price", "pricing", "tuition", "paisa", "hazar",
    "discount", "discounts", "scholarship", "emi", "installment",
    "refund", "cancellation", "privacy", "terms",
    "timing", "timings", "timetable", "hostel", "pg", "transport",
}


class _PureBM25Okapi:
    """Zero-dependency exact Okapi BM25 fallback when rank_bm25 isn't installed."""

    def __init__(self, corpus_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.corpus_size = len(corpus_tokens)
        self.doc_lens = [len(d) for d in corpus_tokens]
        self.avgdl = (sum(self.doc_lens) / self.corpus_size) if self.corpus_size else 1.0
        self.doc_freqs: list[Counter[str]] = []
        df: Counter[str] = Counter()
        for doc in corpus_tokens:
            c = Counter(doc)
            self.doc_freqs.append(c)
            for term in c:
                df[term] += 1
        self.idf = {
            term: math.log(((self.corpus_size - freq + 0.5) / (freq + 0.5)) + 1.0)
            for term, freq in df.items()
        }

    def get_scores(self, query_tokens: list[str]) -> list[float]:
        scores = [0.0] * self.corpus_size
        for q in query_tokens:
            idf = self.idf.get(q)
            if idf is None:
                continue
            for idx, doc_tf in enumerate(self.doc_freqs):
                tf = doc_tf.get(q, 0)
                if tf == 0:
                    continue
                denom = tf + self.k1 * (1.0 - self.b + self.b * (self.doc_lens[idx] / self.avgdl))
                scores[idx] += idf * ((tf * (self.k1 + 1.0)) / denom)
        return scores


@dataclass(frozen=True)
class _IndexedChunk:
    chunk_id: str
    card_id: str
    title: str
    section: str
    text: str
    source_urls: list[str]
    effective_date: str
    tokens: list[str]


class _KnowledgeIndex:
    def __init__(self) -> None:
        self.handbook_version: str = "unknown"
        self.cards: dict[str, dict[str, Any]] = {}
        self.chunks: list[_IndexedChunk] = []
        self.bm25: Any = None
        self.bm25_engine: str = "empty"
        self._load()

    def _index_card(
        self,
        *,
        card_id: str,
        card_type: str,
        title: str,
        content_lf: str,
        source_urls: list[str],
        effective_date: str,
        manifest_sha: str,
        cards: dict[str, dict[str, Any]],
        chunks: list[_IndexedChunk],
    ) -> None:
        computed_sha = sha256_lf(content_lf)
        cards[card_id] = {
            "card_id": card_id,
            "card_type": card_type,
            "title": title,
            "content": content_lf,
            "source_urls": source_urls,
            "effective_date": effective_date,
            "sha256": computed_sha,
            "manifest_sha256": manifest_sha,
            "hash_ok": (not manifest_sha) or (computed_sha == manifest_sha),
            "syllabus_pdf_url": _extract_first(_PDF_URL_RE, content_lf),
            "duration": _extract_first(_DURATION_RE, content_lf),
            "learning_modes": _extract_first(_MODES_RE, content_lf),
        }
        for idx, (section, body) in enumerate(_split_sections(content_lf)):
            searchable = f"{title} {card_id.replace('_', ' ')} {section} {body}"
            chunks.append(
                _IndexedChunk(
                    chunk_id=f"{card_id}::sec-{idx}",
                    card_id=card_id,
                    title=title,
                    section=section,
                    text=body,
                    source_urls=source_urls,
                    effective_date=effective_date,
                    tokens=_tokenize(searchable),
                )
            )

    def _load(self) -> None:
        if not MANIFEST_PATH.exists():
            raise FileNotFoundError(f"Manifest not found at {MANIFEST_PATH}")

        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        self.handbook_version = manifest.get("handbook_version", "unknown")

        cards: dict[str, dict[str, Any]] = {}
        chunks: list[_IndexedChunk] = []

        for entry in manifest.get("cards", []):
            rel_path = entry["path"]
            card_path = KB_DIR / Path(rel_path)
            if not card_path.exists():
                continue
            content_lf = card_path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
            card_type = "course" if rel_path.startswith("courses/") else "policy"
            self._index_card(
                card_id=entry["card_id"],
                card_type=card_type,
                title=entry["title"],
                content_lf=content_lf,
                source_urls=entry.get("source_urls", []),
                effective_date=entry.get("effective_date", ""),
                manifest_sha=entry.get("sha256", ""),
                cards=cards,
                chunks=chunks,
            )

        # Include human-approved Mode 2 flyer cards so knowledge MCP stays synced with Mode 2 approvals.
        flyer_dir = KB_DIR / "extracted_flyers"
        if flyer_dir.exists():
            for fp in sorted(flyer_dir.glob("*.md")):
                content_lf = fp.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
                fid = f"flyer_{fp.stem}"
                self._index_card(
                    card_id=fid,
                    card_type="flyer",
                    title=f"Approved Flyer: {fp.stem}",
                    content_lf=content_lf,
                    source_urls=["https://www.linkcode.in/"],
                    effective_date=manifest.get("effective_from", ""),
                    manifest_sha="",
                    cards=cards,
                    chunks=chunks,
                )

        self.cards = cards
        self.chunks = chunks
        if chunks:
            tok_corpus = [c.tokens for c in chunks]
            if BM25Okapi is not None:
                self.bm25 = BM25Okapi(tok_corpus)
                self.bm25_engine = "rank_bm25"
            else:
                self.bm25 = _PureBM25Okapi(tok_corpus)
                self.bm25_engine = "pure_python_bm25"


def _extract_first(pattern: re.Pattern[str], text: str) -> str | None:
    m = pattern.search(text)
    return m.group(1).strip() if m else None


def _split_sections(markdown_text: str) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^##\s+", markdown_text)
    sections: list[tuple[str, str]] = []
    for idx, part in enumerate(parts):
        cleaned = part.strip()
        if not cleaned:
            continue
        if idx == 0:
            sections.append(("Header & Metadata", cleaned))
        else:
            lines = cleaned.splitlines()
            heading = lines[0].strip()
            body = "\n".join(lines[1:]).strip() or heading
            sections.append((heading, body))
    return sections


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _expand_query_tokens(query: str) -> list[str]:
    base = _tokenize(query)
    expanded = list(base)
    for tok in base:
        if tok in _SYNONYM_MAP:
            expanded.extend(_SYNONYM_MAP[tok])
    return expanded


def _rrf_merge(ranked_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in ranked_lists:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + (1.0 / (k + rank))
    return scores


_INDEX: _KnowledgeIndex | None = None


def _get_index() -> _KnowledgeIndex:
    global _INDEX
    if _INDEX is None:
        _INDEX = _KnowledgeIndex()
    return _INDEX


def reload_knowledge_index() -> str:
    """Reload local markdown cards & approved Mode 2 flyers atomically."""
    global _INDEX
    fresh = _KnowledgeIndex()
    _INDEX = fresh
    return fresh.handbook_version


def list_active_courses_service() -> ListCoursesOutput:
    index = _get_index()
    courses = [
        CourseSummary(
            card_id=c["card_id"],
            title=c["title"],
            duration=c["duration"],
            learning_modes=c["learning_modes"],
            syllabus_pdf_url=c["syllabus_pdf_url"],
            source_urls=c["source_urls"],
            effective_date=c["effective_date"],
        )
        for c in sorted(index.cards.values(), key=lambda x: x["card_id"])
        if c["card_type"] == "course"
    ]
    return ListCoursesOutput(
        handbook_version=index.handbook_version,
        count=len(courses),
        courses=courses,
    )


def search_hybrid_cards_service(query: str, top_k: int = 5) -> SearchKnowledgeOutput:
    req = SearchKnowledgeInput(query=query, top_k=top_k)
    index = _get_index()

    query_tokens_raw = set(_tokenize(req.query))
    expanded_tokens = _expand_query_tokens(req.query)

    if not index.bm25 or not expanded_tokens:
        return SearchKnowledgeOutput(
            query=req.query,
            handbook_version=index.handbook_version,
            mode="local_bm25",
            results=[],
            abstain_hint=True,
            policy_notice="No indexed knowledge cards available.",
        )

    bm25_scores = index.bm25.get_scores(expanded_tokens)
    title_boost_tokens = {
        t for t in query_tokens_raw if len(t) >= 3 and t not in _MISSING_INFO_TRIGGER_TOKENS
    }
    scored_chunks = []
    for chunk_idx, raw_score in enumerate(bm25_scores):
        chunk = index.chunks[chunk_idx]
        score = float(raw_score)
        if title_boost_tokens and score > 0.0:
            header_tokens = set(_tokenize(f"{chunk.title} {chunk.card_id.replace('_', ' ')}"))
            overlap = len(title_boost_tokens & header_tokens)
            if overlap:
                score += overlap * 2.5
        scored_chunks.append((chunk_idx, score))
    scored_chunks.sort(key=lambda item: item[1], reverse=True)

    best_chunk_by_card: dict[str, tuple[_IndexedChunk, float]] = {}
    bm25_card_ranking: list[str] = []
    for chunk_idx, score in scored_chunks:
        if score <= 0.0:
            continue
        chunk = index.chunks[chunk_idx]
        if chunk.card_id not in best_chunk_by_card:
            best_chunk_by_card[chunk.card_id] = (chunk, float(score))
            bm25_card_ranking.append(chunk.card_id)

    policy_notice: str | None = None
    needs_boundary_policy = bool(query_tokens_raw & _MISSING_INFO_TRIGGER_TOKENS) or (
        "start" in query_tokens_raw and "date" in query_tokens_raw
    )
    if needs_boundary_policy and "policy_missing_info_boundaries" in index.cards:
        policy_notice = (
            "Tuition fees, discounts, EMI plans, exact upcoming batch start dates, "
            "daily timings, and refund/privacy policies are NOT published on linkcode.in. "
            "Do not invent figures; cite policy_missing_info_boundaries and redirect to Book A Demo or counselor."
        )
        if "policy_missing_info_boundaries" not in best_chunk_by_card:
            for chunk in index.chunks:
                if chunk.card_id == "policy_missing_info_boundaries":
                    best_chunk_by_card["policy_missing_info_boundaries"] = (chunk, 0.01)
                    bm25_card_ranking.append("policy_missing_info_boundaries")
                    break

    # Optional Supabase read-only RPC fusion (falls back cleanly if RPC requires vector embeddings)
    mode: str = "local_bm25"
    ranked_lists: list[list[str]] = [bm25_card_ranking[:15]]
    supabase_client = get_knowledge_client()
    if supabase_client is not None:
        try:
            rpc_resp = supabase_client.rpc(
                RPC_MATCH_CHUNKS,
                {"query_text": req.query, "match_count": 15},
            ).execute()
            rows = getattr(rpc_resp, "data", None) or []
            sb_ranking: list[str] = []
            for row in rows:
                cid = row.get("card_id")
                if cid and cid in index.cards and cid not in sb_ranking:
                    sb_ranking.append(cid)
            if sb_ranking:
                ranked_lists.append(sb_ranking)
                mode = "hybrid_supabase_bm25"
        except Exception:
            mode = "local_bm25"

    if mode == "hybrid_supabase_bm25":
        rrf_scores = _rrf_merge(ranked_lists)
        ordered_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)
    else:
        rrf_scores = {cid: best_chunk_by_card[cid][1] for cid in bm25_card_ranking}
        ordered_ids = list(bm25_card_ranking)

    if needs_boundary_policy and "policy_missing_info_boundaries" in ordered_ids:
        ordered_ids.remove("policy_missing_info_boundaries")
        if req.top_k >= 2:
            ordered_ids.insert(1, "policy_missing_info_boundaries")
        else:
            ordered_ids.insert(0, "policy_missing_info_boundaries")

    results: list[SearchHit] = []
    for cid in ordered_ids[: req.top_k]:
        if cid in best_chunk_by_card:
            chunk, raw_score = best_chunk_by_card[cid]
        else:
            chunk = next(c for c in index.chunks if c.card_id == cid)
            raw_score = 0.0
        snippet = chunk.text if len(chunk.text) <= 650 else chunk.text[:647].rstrip() + "..."
        score_val = rrf_scores.get(cid, raw_score)
        results.append(
            SearchHit(
                card_id=chunk.card_id,
                title=chunk.title,
                section=chunk.section,
                snippet=snippet,
                score=round(float(score_val), 4),
                source_urls=chunk.source_urls,
                effective_date=chunk.effective_date,
                retrieval_source="hybrid_rrf" if mode == "hybrid_supabase_bm25" else "bm25",
            )
        )

    abstain_hint = len(results) == 0 or needs_boundary_policy
    return SearchKnowledgeOutput(
        query=req.query,
        handbook_version=index.handbook_version,
        mode=mode,  # type: ignore[arg-type]
        results=results,
        abstain_hint=abstain_hint,
        policy_notice=policy_notice,
    )


def get_card_service(card_id: str, expected_type: str | None = None) -> CardDetailOutput:
    index = _get_index()
    clean_id = card_id.strip()
    card = index.cards.get(clean_id)
    if card is None:
        return CardDetailOutput(
            found=False,
            card_id=clean_id,
            error=f"Unknown card_id '{clean_id}'. Call list_active_courses or search_hybrid_cards for valid IDs.",
        )
    if expected_type and card["card_type"] != expected_type:
        return CardDetailOutput(
            found=False,
            card_id=clean_id,
            error=f"Card '{clean_id}' is type '{card['card_type']}', expected '{expected_type}'.",
        )
    return CardDetailOutput(
        found=True,
        card_id=card["card_id"],
        card_type=card["card_type"],
        title=card["title"],
        content=card["content"],
        syllabus_pdf_url=card["syllabus_pdf_url"],
        source_urls=card["source_urls"],
        effective_date=card["effective_date"],
        sha256=card["sha256"],
    )


@mcp.tool()
def list_active_courses() -> dict[str, Any]:
    """List all approved active Linkcode courses with duration, mode, and official PDF links."""
    return list_active_courses_service().model_dump()


@mcp.tool()
def search_hybrid_cards(query: str, top_k: int = 5) -> dict[str, Any]:
    """Search approved Linkcode course, policy, and flyer cards (BM25 + optional Supabase RRF)."""
    return search_hybrid_cards_service(query=query, top_k=top_k).model_dump()


@mcp.tool()
def get_course_details(card_id: str) -> dict[str, Any]:
    """Return full approved Markdown card for a specific Linkcode course card_id."""
    return get_card_service(card_id=card_id, expected_type="course").model_dump()


@mcp.tool()
def get_policy_card(card_id: str) -> dict[str, Any]:
    """Return full approved Markdown card for a specific Linkcode policy card_id."""
    return get_card_service(card_id=card_id, expected_type="policy").model_dump()


if __name__ == "__main__":
    mcp.run()
