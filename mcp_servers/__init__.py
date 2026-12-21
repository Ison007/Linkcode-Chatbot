"""Linkcode-LLM MCP servers package.

Public servers (safe to mount behind FastAPI public bridge):
- linkcode_knowledge_mcp (read-only)
- linkcode_scheduling_mcp (read + official link only)
- linkcode_leads_mcp (validated append-only)

Admin-only server (never expose to public web routes):
- linkcode_ops_mcp (admin-token gated read + handbook rollback)

Note: linkcode_vision_ingest_mcp is intentionally excluded from this build.
"""
