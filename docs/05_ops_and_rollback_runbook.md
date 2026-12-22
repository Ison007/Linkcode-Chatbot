# 05 — Operations & Rollback Runbook

- **Start Backend Locally:** `uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`
- **Verify KB & Export Fallback:** `python scripts/ingest_kb.py --dry-run` and `python scripts/export_fallback_snapshot.py`
- **Chaos Drill (PC/Ollama Offline):** `python scripts/unplug_pc_drill.py`
- **Atomic Handbook Rollback (Supabase SQL):** `select public.rollback_handbook_version();`
- **Model Rollback (Ollama):** Switch `OLLAMA_MODEL=linkcode-llm:v1` in `.env` and restart FastAPI.
- **Supabase Keep-Alive:** GitHub Action `supabase_keepalive_and_purge.yml` pings `active_courses_view` every 3 days to prevent 7-day Free-tier auto-pause.
- **Admin Surface Protection:** `infra/cloudflare/cloudflared-config.yml` blocks `/api/admin/.*` at the tunnel edge with HTTP 403; Vision endpoints additionally fail closed without `ADMIN_API_TOKEN`.
