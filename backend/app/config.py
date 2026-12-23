"""Central configuration & feature flags for Linkcode-LLM FastAPI backend."""

from __future__ import annotations

import sys
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

if getattr(sys, "frozen", False):
    REPO_ROOT = Path(sys.executable).resolve().parent
else:
    REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    allowed_origins: str = "https://www.linkcode.in,https://linkcode.in,http://localhost:3000,http://localhost:8000"

    # Feature flags (heavy Week 2-4 models stay OFF by default on weak CPUs!)
    feature_enable_reranker: bool = False
    feature_enable_nli: bool = False
    feature_enable_supabase: bool = False
    feature_enable_turnstile: bool = False

    # Local Ollama / Linkcode-LLM
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "linkcode-llm:v1"
    ollama_timeout_s: float = 12.0
    ollama_num_ctx: int = 6144
    ollama_embed_model: str = "bge-m3"

    # Retrieval thresholds
    rag_top_k_bm25: int = 15
    rag_top_k_dense: int = 15
    rag_rrf_k: int = 60
    rag_final_top_k: int = 3
    rag_min_bm25_score: float = 0.25
    rag_min_rerank_prob: float = 0.35

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""

    # Security
    hmac_secret: str = "dev-only-change-in-production-32byte"
    admin_api_token: str = ""
    ops_admin_token: str = ""
    turnstile_secret_key: str = ""
    turnstile_site_key: str = ""

    # Cal.com Free (v2 read-only slots) & Resend Free (no SMS OTP!)
    calcom_api_key: str = ""
    calcom_api_base: str = "https://api.cal.com/v2"
    calcom_cache_ttl_seconds: int = 45
    calcom_event_type_id: str = ""
    calcom_booking_url: str = "https://cal.com/linkcode-pune/free-demo"
    calcom_webhook_secret: str = ""
    resend_api_key: str = ""
    counselor_alert_email: str = "info@linkcode.in"
    resend_from_email: str = "Linkcode Chatbot <noreply@linkcode.in>"

    # Official Linkcode contacts
    official_whatsapp_primary: str = "https://wa.me/+919604430489"
    official_whatsapp_secondary: str = "https://wa.me/917057336919"
    official_phone_display: str = "+91 9604430489 / +91 7057336919"
    official_email: str = "info@linkcode.in"

    # Paths
    knowledge_base_dir: Path = REPO_ROOT / "data" / "knowledge_base"
    system_prompt_path: Path = REPO_ROOT / "training" / "configs" / "system_prompt.txt"
    fallback_catalog_path: Path = REPO_ROOT / "widget" / "app" / "fallback-catalog.json"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.feature_enable_supabase and self.supabase_url and self.supabase_service_role_key)


settings = Settings()
