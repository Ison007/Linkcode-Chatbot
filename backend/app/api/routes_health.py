"""Health, readiness, and read-only approved course catalog endpoints (via linkcode_knowledge_mcp)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status

from backend.app.mcp_client.public_mcp_bridge import (
    ADMIN_ONLY_MCP_SERVERS,
    DEFERRED_MCP_SERVERS,
    IMPLEMENTED_MCP_SERVERS,
    PUBLIC_MCP_SERVERS,
)

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health_check(request: Request) -> dict:
    settings = request.app.state.settings
    ollama = request.app.state.ollama_client
    ollama_status = await ollama.health()
    return {
        "status": "ok",
        "env": settings.app_env,
        "handbook_version": request.app.state.handbook_version,
        "kb_card_count": request.app.state.kb_card_count,
        "kb_chunk_count": request.app.state.kb_chunk_count,
        "retrieval_mode": "hybrid" if settings.supabase_configured else "bm25_local",
        "features": {
            "supabase": settings.supabase_configured,
            "reranker": settings.feature_enable_reranker,
            "nli": settings.feature_enable_nli,
            "turnstile": settings.feature_enable_turnstile,
        },
        "ollama": ollama_status,
        "mcp_servers": {
            "public": list(PUBLIC_MCP_SERVERS),
            "admin_only": list(ADMIN_ONLY_MCP_SERVERS),
            "implemented": list(IMPLEMENTED_MCP_SERVERS),
            "deferred": list(DEFERRED_MCP_SERVERS),
        },
    }


@router.get("/courses")
async def list_courses(request: Request) -> dict:
    return request.app.state.bridge.list_courses()


@router.get("/courses/{card_id}")
async def get_course_detail(card_id: str, request: Request) -> dict:
    card = request.app.state.bridge.get_card(card_id)
    if not card.get("found"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=card.get("error") or "Card not found.")
    return card
