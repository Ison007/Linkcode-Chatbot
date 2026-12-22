"""BGE-M3 (1024-dim) dense embedder adapter supporting local Ollama /api/embed (zero cloud spend).

Falls back cleanly to None when disabled or unreachable so BM25-only local dev runs without pulling 2.2 GB.
"""

from __future__ import annotations

import httpx


class BGEM3Embedder:
    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "bge-m3", timeout_s: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s

    async def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                r = await client.post(
                    f"{self.base_url}/api/embed",
                    json={"model": self.model, "input": texts},
                )
                r.raise_for_status()
                embeddings = r.json().get("embeddings")
                if not embeddings or len(embeddings) != len(texts):
                    return None
                return embeddings
        except (httpx.HTTPError, ValueError):
            return None

    async def embed_query(self, query: str) -> list[float] | None:
        res = await self.embed_texts([query])
        return res[0] if res else None
