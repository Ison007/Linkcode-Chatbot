"""FastAPI entrypoint for Linkcode-LLM Chatbot backend."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.api import (
    routes_admin_data,
    routes_admin_ops,
    routes_admin_vision,
    routes_chat,
    routes_health,
    routes_leads,
    routes_slots,
    routes_webhooks,
)
from backend.app.config import REPO_ROOT, Settings, settings
from backend.app.guardrails.l1_turnstile_ratelimit import SlidingWindowRateLimiter
from backend.app.guardrails.l6_nli_verifier import MultilingualNLIVerifier
from backend.app.llm.ollama_client import OllamaClient
from backend.app.mcp_client.public_mcp_bridge import PublicServiceBridge
from backend.app.notifications.resend_client import ResendClient
from backend.app.rag.bm25_index import HybridBM25Index
from backend.app.rag.ingestor import load_local_knowledge_base
from backend.app.rag.retriever import HybridRetriever


def create_app(app_settings: Settings | None = None) -> FastAPI:
    cfg = app_settings or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        manifest, chunks = load_local_knowledge_base(cfg.knowledge_base_dir, verify_hashes=True)
        bm25_index = HybridBM25Index(chunks)
        retriever = HybridRetriever(cfg, bm25_index)
        app.state.settings = cfg
        app.state.handbook_version = manifest.get("handbook_version", "v1.0.0")
        app.state.kb_card_count = len(manifest.get("cards", []))
        app.state.kb_chunk_count = len(chunks)
        app.state.retriever = retriever
        app.state.bridge = PublicServiceBridge(cfg, retriever)
        app.state.ollama_client = OllamaClient(
            cfg.ollama_base_url,
            cfg.ollama_model,
            timeout_s=cfg.ollama_timeout_s,
            num_ctx=cfg.ollama_num_ctx,
        )
        app.state.resend_client = ResendClient(
            cfg.resend_api_key,
            cfg.resend_from_email,
            cfg.counselor_alert_email,
        )
        app.state.rate_limiter = SlidingWindowRateLimiter()
        def reload_rag() -> dict:
            manifest_fresh, chunks_fresh = load_local_knowledge_base(cfg.knowledge_base_dir, verify_hashes=True)
            bm25_fresh = HybridBM25Index(chunks_fresh)
            retriever_fresh = HybridRetriever(cfg, bm25_fresh)
            app.state.handbook_version = manifest_fresh.get("handbook_version", "v1.0.0")
            app.state.kb_card_count = len(manifest_fresh.get("cards", []))
            app.state.kb_chunk_count = len(chunks_fresh)
            app.state.retriever = retriever_fresh
            app.state.bridge.retriever = retriever_fresh
            mcp_ver = app.state.bridge.reload_knowledge()
            return {
                "handbook_version": app.state.handbook_version,
                "mcp_version": mcp_ver,
                "chunk_count": len(chunks_fresh),
            }

        app.state.reload_rag = reload_rag
        app.state.nli_verifier = MultilingualNLIVerifier(enabled=cfg.feature_enable_nli)
        yield

    app = FastAPI(
        title="Linkcode-LLM Chatbot API",
        version="1.0.0",
        description="Local grounded AI admissions assistant for linkcode.in with 7-layer guardrails & Mode 2 Vision Ingest MCP.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Admin-Token", "X-Ops-Token", "X-Cal-Signature-256"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-XSS-Protection", "0")
        if request.url.path.startswith("/widget"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' https://challenges.cloudflare.com; "
                "style-src 'self'; img-src 'self' data:; connect-src 'self'; "
                "frame-ancestors https://www.linkcode.in https://linkcode.in http://localhost:3000 http://localhost:8000;",
            )
        elif request.url.path.startswith("/admin"):
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none';",
            )
        return response

    app.include_router(routes_health.router)
    app.include_router(routes_chat.router)
    app.include_router(routes_slots.router)
    app.include_router(routes_leads.router)
    app.include_router(routes_webhooks.router)
    app.include_router(routes_admin_vision.router)
    app.include_router(routes_admin_ops.router)
    app.include_router(routes_admin_data.router)

    # Mount static widget & internal admin UI for easy local testing (production serves widget on Cloudflare Pages)
    widget_dir = REPO_ROOT / "widget" / "app"
    if widget_dir.exists():
        app.mount("/widget", StaticFiles(directory=str(widget_dir), html=True), name="widget")
    embed_dir = REPO_ROOT / "widget" / "embed"
    if embed_dir.exists():
        app.mount("/embed", StaticFiles(directory=str(embed_dir)), name="embed")
    admin_dir = REPO_ROOT / "admin_ui"
    if admin_dir.exists():
        app.mount("/admin", StaticFiles(directory=str(admin_dir), html=True), name="admin")

    return app


app = create_app()
