"""True Okapi BM25 lexical index (uses rank-bm25 if installed, else built-in exact IDF BM25)."""

from __future__ import annotations

import math
from collections import Counter

from backend.app.rag.chunker import KnowledgeChunk
from backend.app.rag.synonyms import expand_query_tokens, tokenize

try:
    from rank_bm25 import BM25Okapi  # type: ignore
except ImportError:
    BM25Okapi = None


class _PurePythonBM25Okapi:
    """Zero-dependency exact Okapi BM25 (k1=1.5, b=0.75) for instant CPU lexical retrieval."""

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
        self.idf: dict[str, float] = {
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


class HybridBM25Index:
    def __init__(self, chunks: list[KnowledgeChunk]) -> None:
        self.chunks = list(chunks)
        tokenized = [tokenize(f"{c.title} {c.section} {c.content}") for c in self.chunks]
        if BM25Okapi is not None and tokenized:
            self._engine = BM25Okapi(tokenized)
            self.backend_name = "rank_bm25"
        elif tokenized:
            self._engine = _PurePythonBM25Okapi(tokenized)
            self.backend_name = "pure_python_bm25"
        else:
            self._engine = None
            self.backend_name = "empty"

    def search(self, query: str, *, top_k: int = 15, expand: bool = True) -> list[tuple[KnowledgeChunk, float]]:
        if self._engine is None or not self.chunks:
            return []
        q_tokens = expand_query_tokens(query) if expand else tokenize(query)
        if not q_tokens:
            return []
        raw_scores = list(self._engine.get_scores(q_tokens))
        ranked = sorted(enumerate(raw_scores), key=lambda pair: pair[1], reverse=True)
        return [(self.chunks[i], float(score)) for i, score in ranked[:top_k] if score > 0.0]
