"""Public chat endpoint executing Layers 1 -> 2 -> 3 -> Hybrid RAG -> 4 -> Ollama -> 5 -> 6 -> optional NLI."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from backend.app.guardrails.l1_turnstile_ratelimit import verify_turnstile
from backend.app.guardrails.l2_input_sanitizer import sanitize_user_query
from backend.app.guardrails.l3_injection_screen import screen_query
from backend.app.guardrails.l4_grounding_gate import OFFICIAL_FALLBACK_REPLY, check_grounding
from backend.app.guardrails.l5_llm_schema import parse_llm_json
from backend.app.guardrails.l6_post_verifier import verify_llm_output
from backend.app.llm.prompt_builder import build_chat_messages

router = APIRouter(prefix="/api", tags=["chat"])

INJECTION_REFUSAL_REPLY = (
    "I'm here to help with LinkCode Technologies' courses, syllabus, campus details, and demo bookings! "
    "Feel free to ask about those, or reach our team at +91 9604430489, +91 7057336919, or info@linkcode.in."
)

OLLAMA_OFFLINE_REPLY = (
    "Our AI assistant is taking a quick break right now, so I couldn't pull up a live reply. "
    "You can browse our courses below, book a free demo call, or contact LinkCode directly at "
    "+91 9604430489, +91 7057336919, or info@linkcode.in."
)


class HistoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., max_length=600)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=1000)
    session_id: str | None = Field(default=None, max_length=120)
    history: list[HistoryItem] = Field(default_factory=list, max_length=10)
    turnstile_token: str | None = None


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    cited_ids: list[str]
    abstain: bool
    action_hint: str
    retrieval_mode: str
    guardrail_stage: str
    verifier_flags: list[str] = Field(default_factory=list)
    degraded: bool = False
    ai_disclosure: str = "AI Assistant (Linkcode-LLM)"
    latency_ms: int


@router.post("/chat", response_model=ChatResponse)
async def chat_endpoint(req: ChatRequest, request: Request) -> ChatResponse:
    started = time.perf_counter()
    settings = request.app.state.settings
    limiter = request.app.state.rate_limiter
    bridge = request.app.state.bridge
    ollama = request.app.state.ollama_client
    nli = request.app.state.nli_verifier

    session_id = (req.session_id or str(uuid.uuid4())).strip()
    client_ip = request.client.host if request.client else "unknown"

    # Layer 1: Rate limit + Turnstile
    allowed, limit_reason = limiter.check(session_id, client_ip)
    if not allowed:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=limit_reason)

    if not await verify_turnstile(
        req.turnstile_token,
        settings.turnstile_secret_key,
        remote_ip=client_ip,
        enabled=settings.feature_enable_turnstile,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Turnstile verification failed.")

    # Layer 2: Unicode NFKC, invisible stripping, PII scrubbing
    sanitized = sanitize_user_query(req.message)

    # Layer 3: Prompt-injection & off-topic screen (allows legit Cyber Security inquiries!)
    decision = screen_query(sanitized.text)
    if decision.blocked:
        elapsed = int((time.perf_counter() - started) * 1000)
        await bridge.save_chat_log(
            session_id=session_id,
            visitor_ip=client_ip,
            query_redacted=sanitized.redacted_text,
            reply_text=INJECTION_REFUSAL_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode="skipped",
            guardrail_stage=f"l3_blocked:{decision.reason}",
            verifier_flags=[],
            latency_ms=elapsed,
        )
        return ChatResponse(
            session_id=session_id,
            reply=INJECTION_REFUSAL_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode="skipped",
            guardrail_stage=f"l3_blocked:{decision.reason}",
            latency_ms=elapsed,
        )

    # Hybrid RAG Retrieval
    retrieval = await bridge.search_knowledge(sanitized.text)

    # Layer 4: Grounding gate (0 match -> instant deterministic abstention, zero GPU cost)
    grounding = check_grounding(retrieval)
    if not grounding.passed:
        elapsed = int((time.perf_counter() - started) * 1000)
        await bridge.save_unanswered_topic(sanitized.redacted_text, grounding.reason, retrieval.top_bm25_score)
        await bridge.save_chat_log(
            session_id=session_id,
            visitor_ip=client_ip,
            query_redacted=sanitized.redacted_text,
            reply_text=grounding.fallback_reply,
            cited_ids=[],
            abstain=True,
            action_hint="book_demo",
            retrieval_mode=retrieval.mode,
            guardrail_stage=f"l4_abstained:{grounding.reason}",
            verifier_flags=[],
            latency_ms=elapsed,
        )
        return ChatResponse(
            session_id=session_id,
            reply=grounding.fallback_reply,
            cited_ids=[],
            abstain=True,
            action_hint="book_demo",
            retrieval_mode=retrieval.mode,
            guardrail_stage=f"l4_abstained:{grounding.reason}",
            latency_ms=elapsed,
        )

    # Prompt construction (exact match to training/configs/system_prompt.txt & train.jsonl)
    history_dicts = [{"role": h.role, "content": sanitize_user_query(h.content, max_chars=400).text} for h in req.history]
    messages, attached_cards, allowed_urls = build_chat_messages(
        user_query=sanitized.text,
        chunks=retrieval.chunks,
        system_prompt_path=settings.system_prompt_path,
        history=history_dicts,
    )

    # Local Ollama inference (no litellm, think=False, temperature=0.0)
    ollama_res = await ollama.chat_json(messages, temperature=0.0)
    if not ollama_res.ok:
        elapsed = int((time.perf_counter() - started) * 1000)
        await bridge.save_chat_log(
            session_id=session_id,
            visitor_ip=client_ip,
            query_redacted=sanitized.redacted_text,
            reply_text=OLLAMA_OFFLINE_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="book_demo",
            retrieval_mode=retrieval.mode,
            guardrail_stage=f"ollama_fallback:{ollama_res.error}",
            verifier_flags=[],
            latency_ms=elapsed,
        )
        return ChatResponse(
            session_id=session_id,
            reply=OLLAMA_OFFLINE_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="book_demo",
            retrieval_mode=retrieval.mode,
            guardrail_stage=f"ollama_fallback:{ollama_res.error}",
            degraded=True,
            latency_ms=elapsed,
        )

    # Layer 5: Strict JSON schema check
    payload, schema_err = parse_llm_json(ollama_res.raw_content)
    if payload is None:
        elapsed = int((time.perf_counter() - started) * 1000)
        flags = [f"l5:{schema_err or 'invalid'}"]
        await bridge.save_chat_log(
            session_id=session_id,
            visitor_ip=client_ip,
            query_redacted=sanitized.redacted_text,
            reply_text=OFFICIAL_FALLBACK_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode=retrieval.mode,
            guardrail_stage="l5_blocked",
            verifier_flags=flags,
            latency_ms=elapsed,
        )
        return ChatResponse(
            session_id=session_id,
            reply=OFFICIAL_FALLBACK_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode=retrieval.mode,
            guardrail_stage="l5_blocked",
            verifier_flags=flags,
            latency_ms=elapsed,
        )

    # Layer 6: Deterministic Python Output Verifier
    v_res = verify_llm_output(payload, attached_cards, allowed_source_urls=allowed_urls)
    if not v_res.passed:
        elapsed = int((time.perf_counter() - started) * 1000)
        await bridge.save_chat_log(
            session_id=session_id,
            visitor_ip=client_ip,
            query_redacted=sanitized.redacted_text,
            reply_text=OFFICIAL_FALLBACK_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode=retrieval.mode,
            guardrail_stage="l6_blocked",
            verifier_flags=v_res.flags,
            latency_ms=elapsed,
        )
        return ChatResponse(
            session_id=session_id,
            reply=OFFICIAL_FALLBACK_REPLY,
            cited_ids=[],
            abstain=True,
            action_hint="contact_counselor",
            retrieval_mode=retrieval.mode,
            guardrail_stage="l6_blocked",
            verifier_flags=v_res.flags,
            latency_ms=elapsed,
        )

    # Optional Layer 6b: Multilingual NLI Entailment Check (OFF by default)
    if nli.enabled and not payload.abstain:
        premise = "\n".join(attached_cards[cid] for cid in payload.cited_ids if cid in attached_cards)
        nli_res = nli.check_entailment(premise, payload.reply)
        if not nli_res.passed:
            elapsed = int((time.perf_counter() - started) * 1000)
            flags = [f"nli_contradiction:{nli_res.contradiction_prob}"]
            await bridge.save_chat_log(
                session_id=session_id,
                visitor_ip=client_ip,
                query_redacted=sanitized.redacted_text,
                reply_text=OFFICIAL_FALLBACK_REPLY,
                cited_ids=[],
                abstain=True,
                action_hint="contact_counselor",
                retrieval_mode=retrieval.mode,
                guardrail_stage="l6_nli_blocked",
                verifier_flags=flags,
                latency_ms=elapsed,
            )
            return ChatResponse(
                session_id=session_id,
                reply=OFFICIAL_FALLBACK_REPLY,
                cited_ids=[],
                abstain=True,
                action_hint="contact_counselor",
                retrieval_mode=retrieval.mode,
                guardrail_stage="l6_nli_blocked",
                verifier_flags=flags,
                latency_ms=elapsed,
            )

    elapsed = int((time.perf_counter() - started) * 1000)
    await bridge.save_chat_log(
        session_id=session_id,
        visitor_ip=client_ip,
        query_redacted=sanitized.redacted_text,
        reply_text=payload.reply,
        cited_ids=payload.cited_ids,
        abstain=payload.abstain,
        action_hint=payload.action_hint,
        retrieval_mode=retrieval.mode,
        guardrail_stage="ok",
        verifier_flags=[],
        latency_ms=elapsed,
    )
    return ChatResponse(
        session_id=session_id,
        reply=payload.reply,
        cited_ids=payload.cited_ids,
        abstain=payload.abstain,
        action_hint=payload.action_hint,
        retrieval_mode=retrieval.mode,
        guardrail_stage="ok",
        latency_ms=elapsed,
    )
