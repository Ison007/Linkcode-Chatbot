"""Linkcode-LLM MCP servers package (all 5 servers integrated).

Public servers (safe behind FastAPI public bridge — zero admin/delete/read-all powers):
- linkcode_knowledge_mcp (read-only approved KB & course catalog)
- linkcode_scheduling_mcp (read-only Cal.com v2 slots + official link only)
- linkcode_leads_mcp (validated DPDP append-only leads + PII-scrubbed unanswered log)

Admin-only servers (NEVER exposed on public web routes; Cloudflare Tunnel blocks /api/admin/*):
- linkcode_ops_mcp (OPS_ADMIN_TOKEN fail-closed reads, health probe & atomic handbook rollback)
- linkcode_vision_ingest_mcp (ADMIN_API_TOKEN fail-closed Mode 2 dual-pass Vision staging)
"""
