# 06 — Architecture Decisions

1. **Direct `httpx` to Ollama (Zero `litellm`):** Avoids the two 2026 PyPI supply-chain compromises and reduces dependency attack surface.
2. **`max_seq_length = 6144` & `num_ctx = 6144`:** `train.jsonl` multi-card context rows reach ~4,505 tokens (`max=15,766` chars); `4096` would silently truncate ground-truth cards.
3. **All 5 MCP Servers Integrated with Strict Public vs Admin Isolation:** Public routes use only `linkcode_knowledge_mcp` (read-only), `linkcode_scheduling_mcp` (Cal.com v2 TTL-cached read-only + official link), and `linkcode_leads_mcp` (validated DPDP append-only). Admin-only `linkcode_ops_mcp` (`OPS_ADMIN_TOKEN`) and `linkcode_vision_ingest_mcp` (`ADMIN_API_TOKEN`) sit strictly under `/api/admin/*`, fail closed, and are blocked at the Cloudflare Tunnel edge (`403`).
4. **Pure-Python BM25 Fallback:** `backend/app/rag/bm25_index.py` works out of the box even when `rank-bm25` isn't installed, matching Okapi BM25 scoring.
5. **LF-Normalized Manifest SHA-256:** Prevents false hash mismatches between Windows CRLF git checkouts and Linux CI runners (`.gitattributes` + `normalize_lf()`).
6. **Zero-AI Fallback Catalog:** Widget switches automatically to `widget/app/fallback-catalog.json` if the host PC sleeps or Ollama exceeds 5.5s.
7. **Supabase Free over Render Free Postgres:** Render Free Postgres expires after 30 days; Supabase Free provides durable `pgvector` HNSW + strict RLS (kept awake via 3-day GitHub Action).
