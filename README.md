# Linkcode-LLM (`linkcode.in` Zero-Budget Self-Hosted AI Admissions Assistant)

Self-hosted, context-grounded, guardrailed AI admissions assistant for **Linkcode Technologies** (Office No. 12, 3rd Floor, Barve Memorial Complex, JM Road, Shivajinagar, Pune 411005) — built for **₹0 paid Cloud AI spend**.

## Current Build Scope (Verified)
- **Data verified** (`data/`):
  - **17 approved knowledge cards** (`12` courses + `5` policies) — `17/17` SHA-256 hashes verified against `data/knowledge_base/manifest.json` (LF-normalized).
  - **584 Mode 1 SFT records** (`534` train / `50` val, `0` errors, `0` train↔val overlap, `0` leakage hits against `locked_100q.jsonl`).
  - **100 locked evaluation questions** (`data/eval_locked/locked_100q.jsonl`) held strictly out of training.
- **Built & ready (lightweight CPU tests only — heavy GPU training deferred to night batch):**
  - `supabase/` — Complete Postgres + `pgvector` schema, HNSW index, atomic swap/rollback RPCs, RLS padlock, DPDP 90d/1yr purge, Vision staging tables, and 12-course seed.
  - `training/` & `serving/` — Mode 1 QLoRA NF4 (`Qwen3-4B/8B`, `thinking=OFF`, `max_seq_length=6144`) scripts, YAML configs, Jinja chat template, Kaggle T4 x2 notebooks, Ollama Modelfiles, and health probe.
  - `vision_pipeline/` — Mode 2 dual-pass image ingestion & self-learning (`file_screener`, OpenCV `preprocess`, `ocr_paddle`, `layout_docling`, `vlm_qwen`, `consensus_checker`, `qa_synthesizer`, Kaggle VLM notebook).
  - `mcp_servers/linkcode_vision_ingest_mcp/` — **Only** the admin-only File/Vision Ingest FastMCP server (built as required for Mode 2 training). The other 4 MCP servers (`knowledge`, `scheduling`, `leads`, `ops`) are intentionally **not** built yet per scope; `backend/app/mcp_client/public_mcp_bridge.py` connects directly to Hybrid RAG, Cal.com HTTP, and Supabase instead.
  - `backend/` — FastAPI orchestrator, Hybrid RAG (`chunker`, `synonyms`, Okapi `bm25_index`, `rrf`, `embedder`, optional `reranker`, atomic `ingestor`), 7-layer guardrails (`l1`–`l6` + optional NLI + HMAC), direct `httpx` Ollama client (zero `litellm`), Resend alerts, and admin vision review API.
  - `widget/` & `admin_ui/` — XSS-safe (`textContent` only) embeddable `<iframe>` widget with `4–6s` Zero-AI static fallback (`fallback-catalog.json`), DPDP 18+/Privacy consent form, and internal Mode 2 1-click staging approval UI.
  - `evals/`, `tests/`, `scripts/`, `infra/` — Leakage guard, RAG/100-Q/red-team runners, unit test suites, PC hardware audit, unplug-PC drill, Cloudflare Tunnel config, and GitHub Actions workflows.

## 4 Isolated Python Environments (Avoid Dependency Collisions)
1. **Backend & RAG:** `backend/pyproject.toml` (`fastapi`, `pydantic>=2`, `httpx`, `rank-bm25`, `supabase`)
2. **Mode 1 Kaggle GPU Training:** `training/requirements-kaggle.txt` (`unsloth`, `trl`, `peft`, `bitsandbytes`, `gguf`)
3. **Mode 2 Vision Ingestion:** `vision_pipeline/requirements-vision.txt` (`opencv-python-headless`, `pillow`, `paddleocr`, `docling`, `qwen-vl-utils`)
4. **Evals:** `evals/requirements-eval.txt`

## Quick Start (Zero Heavy Training / Zero Cloud Keys Needed)
```powershell
# 1. Audit local PC hardware (decides Qwen 3 4B vs 8B)
python scripts/check_hardware.py

# 2. Verify dataset & zero train/eval leakage
python data/scripts/audit_dataset.py --dataset data/training/mode1_sft/train.jsonl --manifest data/knowledge_base/manifest.json --locked-eval data/eval_locked/locked_100q.jsonl
python evals/check_leakage.py

# 3. Export static Zero-AI fallback catalog from knowledge_base/
python scripts/export_fallback_snapshot.py

# 4. Run full CPU unit tests (guardrails, hybrid RAG, DPDP, vision consensus, MCP isolation)
pytest -q

# 5. Start local backend (runs BM25-only local fallback until Supabase/Ollama are turned on)
uvicorn backend.app.main:app --reload --port 8000
```

## Night-Time Kaggle Training Workflow (Mode 1 + Mode 2 )
1. Check `training/configs/sft_v1.yaml` (default `Qwen/Qwen3-4B`, `max_seq_length: 6144` so the longest 15.7k-char multi-card row is never truncated!).
2. Preview formatted prompt tokens locally (zero GPU): `python training/src/format_prompts.py --input data/training/mode1_sft/train.jsonl --dry-run`
3. Upload `data/training/mode1_sft/{train,val}.jsonl`, `data/eval_locked/locked_100q.jsonl`, and `training/notebooks/` to **Kaggle T4 x2**.
4. Run `01_base_model_benchmark.ipynb` -> `02_train_qlora_sft.ipynb` -> `03_eval_and_gguf_export.ipynb`.
5. On the Linkcode office PC: run `serving/ollama/pull_and_register.ps1` and verify with `python serving/health_probe.py`.

## Known Repo Note
- Commit `d8c74b2` accidentally tracked `data/scripts/__pycache__/*.cpython-314.pyc`; `.gitignore` now blocks `__pycache__/`. Run `git rm -r --cached data/scripts/__pycache__` on your next commit to clean history going forward.
- `data/eval_locked/mode2_10_flyers_gold.json` is an empty template awaiting 10 real Linkcode flyers with human-verified prices/dates.
