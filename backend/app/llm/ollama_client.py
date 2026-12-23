"""Direct async Ollama / Linkcode-LLM client (ZERO litellm dependency).

Calls Ollama's native POST /api/chat with:
  • think: False  (disables Qwen3 <think> mode for strict JSON speed & cleanliness)
  • temperature: 0.0
  • format: OLLAMA_JSON_SCHEMA (constrained grammar output)
  • num_ctx: settings.ollama_num_ctx (default 6144 — matches train.jsonl max length)
  • strict timeout circuit breaker (default 4.5s)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from backend.app.guardrails.l5_llm_schema import OLLAMA_JSON_SCHEMA

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OllamaReply:
    ok: bool
    raw_content: str
    error: str | None = None
    model: str = ""
    eval_duration_ms: int | None = None


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout_s: float = 4.5,
        num_ctx: int = 6144,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.num_ctx = num_ctx

    async def health(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                models = [m.get("name", "") for m in r.json().get("models", [])]
                return {
                    "reachable": True,
                    "target_model": self.model,
                    "target_loaded": any(m == self.model or m.startswith(f"{self.model}:") for m in models),
                    "available_models": models,
                }
        except (httpx.HTTPError, ValueError) as exc:
            return {
                "reachable": False,
                "target_model": self.model,
                "target_loaded": False,
                "error": str(exc),
            }

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        timeout_s: float | None = None,
    ) -> OllamaReply:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "format": OLLAMA_JSON_SCHEMA,
            "options": {
                "temperature": temperature,
                "top_p": 0.9,
                "num_ctx": self.num_ctx,
                "num_predict": 420,
            },
        }
        effective_timeout = timeout_s if timeout_s is not None else self.timeout_s
        try:
            async with httpx.AsyncClient(timeout=effective_timeout) as client:
                r = await client.post(f"{self.base_url}/api/chat", json=payload)
                r.raise_for_status()
                body = r.json()
        except httpx.TimeoutException:
            logger.warning("Ollama timeout after %.2fs for model=%s", effective_timeout, self.model)
            return OllamaReply(ok=False, raw_content="", error="ollama_timeout", model=self.model)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Ollama error: %s", exc)
            return OllamaReply(ok=False, raw_content="", error=f"ollama_error:{type(exc).__name__}", model=self.model)

        msg = body.get("message") or {}
        content = str(msg.get("content") or "").strip()
        if not content:
            return OllamaReply(ok=False, raw_content="", error="ollama_empty_response", model=self.model)

        dur_ns = body.get("total_duration") or body.get("eval_duration")
        dur_ms = int(dur_ns / 1_000_000) if isinstance(dur_ns, (int, float)) else None
        return OllamaReply(
            ok=True,
            raw_content=content,
            model=str(body.get("model") or self.model),
            eval_duration_ms=dur_ms,
        )
