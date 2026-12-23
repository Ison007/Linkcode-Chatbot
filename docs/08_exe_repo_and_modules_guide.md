# 08 — Complete Run, EXE, GitHub Repo & All-Modules Guide

Everything anyone needs to run **Linkcode-Chatbot (`Linkcode-LLM v1.0`)** — **either via the portable `.exe` bundle OR directly from GitHub without `.exe`** — plus a module-by-module manual.

---

## Important Note: Why `.env` and the `2.33 GB` `.gguf` Are NOT Inside GitHub

1. **`.env` is intentionally NEVER pushed to GitHub.** Pushing real tokens/API keys to a public repo immediately exposes them to anyone on the internet. Instead, GitHub contains `.env.example`, and the `.exe` launcher automatically creates a **fresh private `.env`** with unique random `ADMIN_API_TOKEN`, `OPS_ADMIN_TOKEN`, and `HMAC_SECRET` on every device's first run.
2. **`linkcode-llm-v1-q4_k_m.gguf` (`2.33 GB`) exceeds GitHub's hard limits:**
   - Normal Git push hard limit: **`100 MB`** per file.
   - GitHub Releases asset limit: **`2.0 GB`** per file (`2.33 GB` exceeds it).
   - Git LFS Free tier: **`1 GB`** storage/bandwidth per month.
3. **Free ways to share the fine-tuned `2.33 GB` model with teammates:**
   - **Portable folder / USB / Google Drive / OneDrive (easiest):** Share `release\Linkcode-Chatbot-Portable\` (already includes `Linkcode-Chatbot.exe` + `models\linkcode-llm-v1-q4_k_m.gguf` + UIs + KB + configs!).
   - **Hugging Face Hub (free, up to 50 GB/file — best for teams):**
     ```powershell
     # Uploader (you):
     $env:HF_TOKEN="hf_your_write_token"
     python training/src/push_to_registry.py --repo your-org/linkcode-llm-private --version v1.0

     # Teammate (pulls + registers in Ollama in 1 step):
     $env:HF_TOKEN="hf_read_token"
     .\serving\ollama\pull_and_register.ps1 -RepoId "your-org/linkcode-llm-private" -VersionTag "v1.0" -OllamaTag "linkcode-llm:v1"
     ```
   - `models\gguf_manifest.json` (tiny JSON metadata + SHA-256 checksum) lets anyone verify their downloaded `.gguf` matches bit-for-bit.

---

## Method 1 — Run via Portable `.exe` (No Python Needed!)

### What's Inside `Linkcode-Chatbot-Portable\`
```text
Linkcode-Chatbot-Portable\
├── Linkcode-Chatbot.exe        # Bundled FastAPI server + all 5 MCPs + RAG + Guardrails + Launcher
├── .env.example                # Safe template (auto-generates fresh .env on first launch!)
├── HOW_TO_RUN.txt              # 5-step quick reference
├── models\
│   ├── linkcode-llm-v1-q4_k_m.gguf   # Fine-tuned Qwen3-4B Q4_K_M brain (2.33 GB)
│   └── gguf_manifest.json            # SHA-256 integrity manifest
├── widget\                     # Student chat bubble & embed loader (editable)
├── admin_ui\                   # Tabbed Admin Console (editable)
├── data\knowledge_base\        # 17 official cards + manifest.json + admin overrides persist here!
├── evals\reports\              # Eval scorecards shown inside Admin Ops tab
├── serving\ & training\configs\# Ollama Modelfiles & system_prompt.txt
└── docs\                       # Full documentation
```

### Exact Steps on a New Windows PC
1. **Install Ollama (free, one-time):** Download & install from **https://ollama.com/download**.
2. **Copy `Linkcode-Chatbot-Portable\`** to any folder on the PC (e.g. `C:\Linkcode-Chatbot-Portable\`).
3. **Double-click `Linkcode-Chatbot.exe`.** What happens automatically:
   - First run creates a fresh `.env` with unique random `HMAC_SECRET`, `ADMIN_API_TOKEN`, and `OPS_ADMIN_TOKEN` (printed clearly in the black console window **and** saved in `.env`).
   - Starts Ollama automatically if it isn't running yet.
   - Auto-registers **`linkcode-llm:v1`** inside Ollama from `models\linkcode-llm-v1-q4_k_m.gguf` if not already loaded.
   - Starts FastAPI on `http://127.0.0.1:8000` and **opens your browser automatically** at `http://127.0.0.1:8000/widget/`!
4. **Open Admin Console:** Visit `http://127.0.0.1:8000/admin/`, paste the `ADMIN_API_TOKEN` and `OPS_ADMIN_TOKEN` shown in the console / `.env`, and click **Load Dashboard**.
5. **Stop:** Close the black console window or press `Ctrl + C`.
6. **Optional cloud plug-ins:** Open `.env` in Notepad to add **Cal.com**, **Supabase**, or **Resend** keys, then close and re-open `Linkcode-Chatbot.exe`.

> **CPU-only PCs (no NVIDIA GPU, ≥ 8 GB RAM):** Works out of the box! Edit `OLLAMA_TIMEOUT_S=25` inside `.env` and `CHAT_TIMEOUT_MS = 28000` in `widget\app\app.js` if replies take ~6–15s on CPU.
> **Note:** On **Windows SmartScreen**, click *"More info → Run anyway"* if it warns about an unsigned personal `.exe`.

### How to Rebuild `Linkcode-Chatbot.exe` Yourself
```powershell
Set-Location 'C:\Users\omsal\.gemini\antigravity\scratch\Linkcode-Chatbot'
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
# Add -SkipModelCopy if you want just the ~45 MB app bundle without copying the 2.33 GB GGUF
```

---

## Method 2 — Run From Normal GitHub Repo (Without `.exe`)

```powershell
# 1. Clone repo
git clone https://github.com/Ison007/Linkcode-Chatbot.git
Set-Location Linkcode-Chatbot

# 2. Install lightweight runtime dependencies (Python 3.11+)
pip install fastapi pydantic pydantic-settings httpx uvicorn jinja2 pyyaml numpy pillow pymupdf opencv-python-headless pytest

# 3. Copy .env template & generate unique private tokens
Copy-Item .env.example .env
python -c "import secrets; print('HMAC=' + secrets.token_hex(32)); print('ADMIN=' + secrets.token_hex(24)); print('OPS=' + secrets.token_hex(24))"
# Paste those into .env as HMAC_SECRET, ADMIN_API_TOKEN, and OPS_ADMIN_TOKEN

# 4. Place linkcode-llm-v1-q4_k_m.gguf into training\outputs\linkcode-llm-v1-gguf\
#    (from Google Drive, USB, or Hugging Face pull_and_register.ps1)

# 5. Install Ollama (https://ollama.com/download), register & warm up the model
ollama create linkcode-llm:v1 -f serving/ollama/Modelfile.linkcode-v1
python serving/health_probe.py --model linkcode-llm:v1 --timeout 60

# 6. Verify everything passes
python -m pytest -q

# 7. Run Ollama (Terminal 1) and FastAPI (Terminal 2)
ollama serve
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
Open:
- **Student Chat Widget:** `http://127.0.0.1:8000/widget/`
- **Admin Console:** `http://127.0.0.1:8000/admin/`
- **API Health:** `http://127.0.0.1:8000/api/health`

*(Optional: you can also run `python packaging/launcher.py` directly from the repo instead of steps 5 & 7!)*

---

## Complete Module-by-Module Manual

| Module | URL / Location | How to Use It |
| :--- | :--- | :--- |
| **1. Student Chat Widget** | `/widget/` (or embed via `/embed/linkcode-chat-loader.js`) | Ask about any of LinkCode's 12 courses, syllabus PDFs, campus address, Cyber Security syllabus, or demos. Use quick chips (`Courses`, `Full Stack`, `Duration`, `Campus`), **Free Demo Slots** (Cal.com preview), or **Request Callback** (DPDP 18+ & Privacy form). Falls back safely to `Catalog Mode` if Ollama is offline. |
| **2. Admin Overview & RAG Control** | `/admin/` → **Overview & RAG** (`ADMIN_API_TOKEN`) | Shows live green/amber cards for **Supabase RAG**, **Cal.com v2**, **Resend**, and **Active KB counts**. Click **1-Click Reload Local RAG** after editing files, or **Sync KB to Supabase RAG** to atomically push a new timestamped handbook version (optionally with Ollama `bge-m3` embeddings). |
| **3. 1-Click Courses & Batch Manager** | `/admin/` → **Courses & Batch Timings** (`ADMIN_API_TOKEN`) | Edit any course's **Duration**, **Learning Modes**, **Batch Timings**, **Next Batch Start Date** (`YYYY-MM-DD`), **Approved Fee (INR)**, **Syllabus PDF URL**, or **Notes**, then click **Save & Apply Live** — updates `/api/chat`, `knowledge_mcp`, `fallback-catalog.json`, and Supabase `public.courses` immediately (**zero restart!**). **Reset to Website Default** reverts back to verbatim `linkcode.in` state. Publish temporary holiday/event notices via **Official Announcement**. |
| **4. Mode 2 Flyer Scanner (`vision_pipeline/` + `linkcode_vision_ingest_mcp`)** | `/admin/` → **Flyer Queue (Mode 2)** (`ADMIN_API_TOKEN`) | Drop official posters/PDFs into `data/raw_flyers/`, call `POST /api/admin/vision/extract` (uses OpenCV + PaddleOCR/Docling + optional Qwen3-VL), inspect **`GREEN` / `YELLOW` / `RED`** conflict flags (catches fee mismatches, reversed strikethrough prices, hidden prompt injections, fake phones/URLs), then click **Approve & Apply Live** (hot-reloads RAG immediately), **Reject**, or **Generate SFT Drafts** (writes leakage-checked pairs to `staged_pairs.jsonl`). |
| **5. Ops, Eval Scorecards & Rollback (`linkcode_ops_mcp`)** | `/admin/` → **Ops, Evals & Rollback** (`OPS_ADMIN_TOKEN`) | **System Health** checks `manifest.json` SHA-256, Ollama, and Supabase. **Eval Scorecards** displays metric tables from Supabase `eval_runs` or local `evals/reports/*.json`. **Flagged Chats** shows blocked/abstained turns (PII-scrubbed). **1-Click Rollback** calls the atomic `rollback_handbook_version` SQL RPC. |
| **6. Public MCP Servers (3)** | `mcp_servers/linkcode_{knowledge, scheduling, leads}_mcp/` | **Read/append-only** behind `public_mcp_bridge.py`: `knowledge_mcp` serves `GET /api/courses` & card search; `scheduling_mcp` serves `GET /api/slots` (Cal.com v2, 45s TTL cache) & `GET /api/booking-info`; `leads_mcp` validates DPDP leads & scrubs spaced/dashed Indian phone numbers. Install `fastmcp>=2.0.0` if running them standalone over stdio/SSE. |
| **7. Guardrails (Layers 1–6)** | `backend/app/guardrails/` | L1 Turnstile + Hostel-NAT rate limit → L2 Unicode NFKC + invisible strip + PII scrub → L3 Prompt-injection screen (allows legit Cyber Security questions!) → L4 Grounding cutoff → L5 Strict Pydantic JSON schema → L6 Deterministic verifier (money/LPA/duration/%/citations/URLs/homoglyphs/guarantees) → optional L6b NLI (`FEATURE_ENABLE_NLI=false`). |
| **8. Cal.com Free Scheduling** | `GET /api/slots`, `POST /api/webhooks/calcom` | Add `CALCOM_API_KEY`, `CALCOM_EVENT_TYPE_ID`, `CALCOM_BOOKING_URL`, `CALCOM_WEBHOOK_SECRET` in `.env`. Read-only previews prevent fake booking confirmations; webhooks enforce constant-time HMAC-SHA256. |
| **9. Supabase Free RAG & DPDP** | `supabase/migrations/001`–`006` + `seed_courses_v1.sql` | Run SQL files in order `001 → 006 → seed_courses_v1.sql`. Set `FEATURE_ENABLE_SUPABASE=true` + keys in `.env`. GitHub Action `supabase_keepalive_and_purge.yml` pings every 3 days (prevents auto-pause) and deletes `chat_logs` > 90d & `leads` > 365d. |
| **10. Mode 1 Training & Export** | `training/src/{format_prompts, train_sft, export_gguf, push_to_registry}.py` | Retrain with `python -W ignore training/src/train_sft.py --config training/configs/sft_v1.yaml` (`bf16: true` for RTX 3060 Ampere; `fp16: true` for Kaggle T4). For `v1.1` incremental retraining on approved Mode 2 flyers, use `sft_v1_1.yaml`. |
| **11. Testing, Evals & Chaos Drill** | `tests/`, `evals/`, `scripts/` | `python -m pytest -q` (85 checks) · `python evals/check_leakage.py` · `python evals/run_rag_eval.py` · `python evals/red_team_suite.py` · `python evals/run_100q_eval.py` · `python scripts/unplug_pc_drill.py` · `python scripts/ingest_kb.py --dry-run`. |
| **12. Production Web Hosting (₹0)** | `infra/cloudflare/` | Host `widget/` on Cloudflare Pages (with `security_headers.txt` CSP `frame-ancestors`), run FastAPI on office PC behind outbound-only `cloudflared-config.yml` (blocks `/api/admin/.*` with HTTP `403`), and drop `<script src="https://chat.linkcode.in/embed/linkcode-chat-loader.js" data-widget-url="https://chat.linkcode.in/widget/" defer></script>` onto `www.linkcode.in`. |
