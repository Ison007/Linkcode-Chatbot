"""Exact runtime prompt builder matching train.jsonl / training/configs/system_prompt.txt 1:1."""

from __future__ import annotations

from pathlib import Path

from backend.app.rag.chunker import KnowledgeChunk

DEFAULT_SYSTEM_HEADER = (
    "You are LinkCode Technologies' AI admissions assistant for linkcode.in (JM Road, Shivajinagar, Pune). "
    "Answer strictly using ONLY the Approved Context Cards provided below. Never invent tuition fees, "
    "discounts, EMI plans, batch start dates, daily timings, refund policies, or job guarantees. "
    "If requested details are absent from the Context Cards, abstain honestly and direct the visitor "
    "to Book A Demo, +91 9604430489, +91 7057336919, or info@linkcode.in. Reply ONLY with valid JSON "
    "containing keys: reply, cited_ids, abstain, action_hint."
)

MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS_PER_MSG = 400


def load_system_header(system_prompt_path: Path | None = None) -> str:
    if system_prompt_path and system_prompt_path.exists():
        text = system_prompt_path.read_text(encoding="utf-8").strip()
        if text:
            return text
    return DEFAULT_SYSTEM_HEADER


def format_context_cards(chunks: list[KnowledgeChunk]) -> tuple[str, dict[str, str], set[str]]:
    """Build exact `### APPROVED CONTEXT CARDS` block + verifier maps."""
    blocks: list[str] = []
    attached_cards: dict[str, str] = {}
    allowed_urls: set[str] = set()

    for ch in chunks:
        source_url = ch.source_urls[0] if ch.source_urls else "https://www.linkcode.in/"
        blocks.append(f"[card_id={ch.card_id} | source={source_url}]\n{ch.content}")
        if ch.card_id in attached_cards:
            attached_cards[ch.card_id] = attached_cards[ch.card_id] + "\n\n" + ch.content
        else:
            attached_cards[ch.card_id] = ch.content
        for u in ch.source_urls:
            allowed_urls.add(u.rstrip(".,;:!?"))

    context_section = "### APPROVED CONTEXT CARDS\n" + "\n\n".join(blocks)
    return context_section, attached_cards, allowed_urls


def build_chat_messages(
    *,
    user_query: str,
    chunks: list[KnowledgeChunk],
    system_prompt_path: Path | None = None,
    history: list[dict[str, str]] | None = None,
) -> tuple[list[dict[str, str]], dict[str, str], set[str]]:
    """Build bounded Ollama messages array with system prompt + retrieved Approved Context Cards."""
    header = load_system_header(system_prompt_path)
    context_block, attached_cards, allowed_urls = format_context_cards(chunks)
    system_content = f"{header}\n\n{context_block}"

    messages: list[dict[str, str]] = [{"role": "system", "content": system_content}]

    # Append bounded sanitized conversation history (never accept client-supplied 'system' role!)
    if history:
        trimmed = history[-MAX_HISTORY_MESSAGES:]
        for item in trimmed:
            role = item.get("role", "")
            if role not in ("user", "assistant"):
                continue
            content = str(item.get("content", "")).strip()[:MAX_HISTORY_CHARS_PER_MSG]
            if content:
                messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": user_query})
    return messages, attached_cards, allowed_urls
