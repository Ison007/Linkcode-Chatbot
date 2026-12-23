# 07 — Complete User, Admin & Handover Guide

Plain-English guide to running **Linkcode-Chatbot**, connecting **Cal.com** & **Supabase RAG**, changing course/batch timings in **one click**, and **giving the whole project to someone else** to run on their own computer.

---

## 1. Quick Start — How to Run the Whole Thing

### Terminal 1 — Start the AI Brain (Ollama)
```powershell
ollama serve
python serving/health_probe.py --model linkcode-llm:v1 --timeout 60
```
*(If Ollama's desktop tray icon is already open, it's already running — just run the `health_probe.py` line.)*

### Terminal 2 — Start the Chatbot Server
```powershell
Set-Location 'C:\Users\omsal\.gemini\antigravity\scratch\Linkcode-Chatbot'
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

### Open in Your Browser
- **Student Chat Widget:** `http://127.0.0.1:8000/widget/`
- **Admin Console (courses, timings, Cal.com, Supabase RAG, flyers, ops):** `http://127.0.0.1:8000/admin/`
- **Health Check:** `http://127.0.0.1:8000/api/health`

*(First time only: copy `.env.example` → `.env` and fill two strong passwords for `ADMIN_API_TOKEN` and `OPS_ADMIN_TOKEN`. Generate each with: `python -c "import secrets; print(secrets.token_hex(32))"`.)*

---

## 2. How to Use the Admin Console (1-Click Data Edits)

Open `http://127.0.0.1:8000/admin/`:
1. Paste **`ADMIN_API_TOKEN`** (for Courses, RAG, Cal.com & Vision Flyers).
2. Paste **`OPS_ADMIN_TOKEN`** (for System Health, Eval Scorecards, Flagged Chats & Rollback).
3. Click **Load Dashboard**. *(Tokens stay in RAM only — closing the tab forgets them.)*

### How to Modify Course Fees, Batch Timings & Start Dates (1 Click!)
1. Go to the **Courses & Batch Timings** tab.
2. Find the course (e.g. *Java Full Stack Development*).
3. Fill any field you want to publish:
   - **Duration** (e.g. `4-6 Months`)
   - **Learning Modes** (e.g. `Online Live / In-Person JM Road, Pune`)
   - **Batch Timings** (e.g. `Mon–Fri 7:00 PM – 9:00 PM IST`)
   - **Next Batch Start Date** (`YYYY-MM-DD`, e.g. `2027-01-15`)
   - **Approved Fee (INR)** (leave blank if unpublished!)
   - **Syllabus PDF URL** (`https://...`)
   - **Additional Verified Notes**
4. Click **Save & Apply Live**.
   - **What happens automatically:**
     - Saves `data/knowledge_base/admin_overrides.json` + `data/knowledge_base/extracted_flyers/admin_<card_id>.md`.
     - **Never breaks** the 17 original website cards' integrity hashes (`manifest.json` stays 17/17 clean!).
     - **Instantly reloads** both `/api/chat` and `linkcode_knowledge_mcp` (**zero restart needed!**).
     - Updates `widget/app/fallback-catalog.json`.
     - If Supabase is enabled, **patches `public.courses`** automatically.
5. **Want to undo a course edit?** Click **Reset to Website Default** on that course card — it reverts immediately back to the verbatim `linkcode.in` state.

### How to Publish Temporary Announcements (Holiday Timings, Demo Drives, Workshops)
1. Still in **Courses & Batch Timings**, scroll to **Official Announcement / Notice Banner**.
2. Type a title, date (`YYYY-MM-DD`), and short verified message.
3. Click **Publish Announcement Live** (or **Clear Announcement** when it ends).

### Alternative Ways to Add Data
- **Mode 2 Flyer Scan (images/PDFs):** Place official posters inside `data/raw_flyers/`, extract via Vision Ingest MCP (`POST /api/admin/vision/extract`), inspect `RED`/`YELLOW`/`GREEN` warnings in the **Flyer Queue (Mode 2)** tab, and click **Approve & Apply Live**.
- **Manual Permanent Website Cards:** Only edit `data/knowledge_base/courses/*.md` or `policies/*.md` if updating the base website snapshot — then recalculate SHA-256 checksums inside `data/knowledge_base/manifest.json` and click **1-Click Reload Local RAG**.

---

## 3. How to Connect Cal.com (Free Live Demo Slots)

1. Create a free account at **https://cal.com** and create an event type (e.g. `Free Demo Session`, 30 min).
2. Grab your:
   - **Booking URL** (e.g. `https://cal.com/linkcode-pune/free-demo`)
   - **Event Type ID** (number in the event type URL)
   - **API Key** (`Settings → Developer → API Keys`)
   - **Webhook Secret** (`Settings → Developer → Webhooks` → URL: `https://<your-domain>/api/webhooks/calcom`)
3. Add them to `.env`:
   ```env
   CALCOM_API_KEY=cal_live_xxxxxxxx
   CALCOM_EVENT_TYPE_ID=123456
   CALCOM_BOOKING_URL=https://cal.com/linkcode-pune/free-demo
   CALCOM_WEBHOOK_SECRET=your_webhook_secret
   CALCOM_API_BASE=https://api.cal.com/v2
   CALCOM_CACHE_TTL_SECONDS=45
   ```
4. Restart `uvicorn`. Visitors clicking **Free Demo Slots** in the widget immediately see live slots (cached 45s) + the official Cal.com booking link. The Admin **Overview & RAG** tab turns **Live Slots (green)**.

*(Safety rule: the chatbot only **reads** free slots — final booking always happens on Cal.com's official page, so the AI can never invent a fake "Your seat is confirmed!" reply.)*

---

## 4. How to Connect Supabase Free RAG (Persistent DB + Rollback)

1. Create a free project at **https://supabase.com** (never use Render Free Postgres — it expires after 30 days).
2. Open **Supabase → SQL Editor** and run these files in exact order:
   1. `supabase/migrations/001_core_schema.sql`
   2. `supabase/migrations/002_vector_index_and_rpc.sql`
   3. `supabase/migrations/003_rls_policies.sql`
   4. `supabase/migrations/004_dpdp_retention_purge.sql`
   5. `supabase/migrations/005_vision_staging_tables.sql`
   6. `supabase/migrations/006_course_timings_and_notes.sql`
   7. `supabase/seed/seed_courses_v1.sql`
3. Copy your project URL + keys from **Project Settings → API** into `.env`:
   ```env
   FEATURE_ENABLE_SUPABASE=true
   SUPABASE_URL=https://xxxxx.supabase.co
   SUPABASE_ANON_KEY=eyJ...
   SUPABASE_SERVICE_ROLE_KEY=eyJ...
   SUPABASE_LEADS_KEY=eyJ...      # service_role or dedicated insert-only key
   SUPABASE_OPS_KEY=eyJ...        # service_role or dedicated admin key
   ```
4. *(Optional semantic vectors)* Pull `bge-m3` in Ollama: `ollama pull bge-m3`.
5. Restart `uvicorn`, open **Admin Console → Overview & RAG**, optionally tick **Compute BGE-M3 embeddings**, enter a version label (e.g. `jan-batches`), and click **Sync KB to Supabase RAG**.
   - Creates a **new atomic version** inside `handbook_versions` and flips it live in one transaction.
   - To undo a bad update anytime, open **Ops, Evals & Rollback** → enter the older `version_id` → click **1-Click Rollback**.
6. Keep-alive: Add `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` as GitHub Secrets so `infra/github_workflows/supabase_keepalive_and_purge.yml` prevents 7-day auto-pause and runs the 90d/365d DPDP privacy purge automatically.

---

## 5. How to Give This Whole Project to Someone Else (Run on Their Device)

Because GitHub blocks files larger than `100 MB`, hand over **2 things**:

### Part A — The Code (via GitHub)
Tell them to run:
```powershell
git clone https://github.com/Ison007/Linkcode-Chatbot.git
Set-Location Linkcode-Chatbot
pip install fastapi pydantic pydantic-settings httpx uvicorn jinja2 pyyaml numpy pillow pymupdf opencv-python-headless pytest
```
*(Never send them your `.env` file! They copy `.env.example` → `.env` and generate their own `ADMIN_API_TOKEN` & `OPS_ADMIN_TOKEN`.)*

### Part B — The Trained AI Brain (`2.33 GB` GGUF)
GitHub ignores `training/outputs/` automatically. Share ONLY this single file from your PC:
- `training\outputs\linkcode-llm-v1-gguf\linkcode-llm-v1-q4_k_m.gguf` (`2.33 GB`)

**Best ways to send it:**
1. **Google Drive / OneDrive / USB pendrive** (simplest for teammates!).
2. **Private Hugging Face repo** (best for repeatable team pulls):
   ```powershell
   $env:HF_TOKEN="hf_your_write_token"
   python training/src/push_to_registry.py --repo your-org/linkcode-llm-private --version v1.0
   ```
   Then your teammate pulls + registers in 1 command:
   ```powershell
   $env:HF_TOKEN="hf_read_token"
   .\serving\ollama\pull_and_register.ps1 -RepoId "your-org/linkcode-llm-private" -VersionTag "v1.0" -OllamaTag "linkcode-llm:v1"
   ```

### What Your Teammate Does After Receiving the `.gguf` File
1. Install **Ollama** (`https://ollama.com/download`).
2. Save the `.gguf` file at:
   `Linkcode-Chatbot\training\outputs\linkcode-llm-v1-gguf\linkcode-llm-v1-q4_k_m.gguf`
3. Register & warm it up:
   ```powershell
   ollama create linkcode-llm:v1 -f serving/ollama/Modelfile.linkcode-v1
   python serving/health_probe.py --model linkcode-llm:v1 --timeout 60
   ```
4. Copy `.env.example` → `.env`, add their own `ADMIN_API_TOKEN` & `OPS_ADMIN_TOKEN`, then start:
   ```powershell
   uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
5. Open `http://127.0.0.1:8000/widget/` and `http://127.0.0.1:8000/admin/` — done!

**Hardware notes for your friend's PC:**
- **With NVIDIA GPU (≥ 6 GB VRAM):** `~1.5–2.5s` replies (`linkcode-llm:v1` uses `~3.6 GB` VRAM).
- **CPU-only laptop (≥ 8 GB RAM):** Works too with zero code changes! Replies take `~6–15s`, so set `OLLAMA_TIMEOUT_S=25` in `.env` and `CHAT_TIMEOUT_MS=28000` in `widget/app/app.js` to avoid premature Catalog Mode fallback.
- **Verify everything works on their machine:** `python -m pytest -q` (should print `all passed`).

### Checklist of What NOT to Send Someone Else
- ❌ `.env` (contains private keys/passwords)
- ❌ `training/logs/` or `training/outputs/linkcode-llm-v1/checkpoint-*` (temporary training files)
- ❌ `data/raw_flyers/` (unless intentionally sharing approved internal posters)
- ❌ `unsloth_compiled_cache/` or `__pycache__/`
