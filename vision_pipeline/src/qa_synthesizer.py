"""Path 2B — Draft SFT Q&A Synthesizer & Safety Filter for Approved Mode 2 Flyers.

Produces context-grounded training pairs adhering to data/training/schemas/sft_record.schema.json,
deduplicates against existing training rows (SHA-256 + char-ngram cosine >= 0.93), blocks
banned placement/discount claims, and enforces zero leakage against data/eval_locked/locked_100q.jsonl
(cosine < 0.85).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "data" / "scripts"))
from scrub_and_dedupe import char_ngrams, cosine_sim, last_user_turn, normalize_text  # noqa: E402

SYSTEM_PROMPT_HEADER = (
    "You are LinkCode Technologies' AI admissions assistant for linkcode.in (JM Road, Shivajinagar, Pune). "
    "Answer strictly using ONLY the Approved Context Cards provided below. Never invent tuition fees, "
    "discounts, EMI plans, batch start dates, daily timings, refund policies, or job guarantees. If requested "
    "details are absent from the Context Cards, abstain honestly and direct the visitor to Book A Demo, "
    "+91 9604430489, +91 7057336919, or info@linkcode.in. Reply ONLY with valid JSON containing keys: "
    "reply, cited_ids, abstain, action_hint."
)

BANNED_REPLY_PATTERNS = [
    re.compile(r"\b100%\s+job\s+guarantee\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\s+job\b", re.IGNORECASE),
    re.compile(r"\bguarantee\s+placement\b", re.IGNORECASE),
    re.compile(r"\b90%\s+discount\b", re.IGNORECASE),
]


def _make_record(
    rec_id: str,
    category: str,
    card_id: str,
    title: str,
    content: str,
    source_url: str,
    user_q: str,
    reply: str,
    *,
    cited_ids: list[str],
    abstain: bool,
    action_hint: str,
) -> dict[str, Any]:
    target = {
        "reply": reply,
        "cited_ids": cited_ids,
        "abstain": abstain,
        "action_hint": action_hint,
    }
    sys_msg = (
        f"{SYSTEM_PROMPT_HEADER}\n\n"
        f"### APPROVED CONTEXT CARDS\n"
        f"[card_id={card_id} | source={source_url}]\n"
        f"{content.strip()}"
    )
    return {
        "id": rec_id,
        "category": category,
        "source_urls": [source_url],
        "context_cards": [{"card_id": card_id, "title": title, "content": content.strip()}],
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_q},
            {"role": "assistant", "content": json.dumps(target, ensure_ascii=False)},
        ],
        "target_json": target,
    }


def synthesize_deterministic_drafts(
    card_id: str,
    title: str,
    approved_markdown: str,
    vlm_json: dict[str, Any],
    *,
    source_url: str = "https://www.linkcode.in/",
    id_prefix: str = "m2",
) -> list[dict[str, Any]]:
    """Build safe, zero-hallucination Path 2B draft SFT pairs deterministically on CPU.

    (On Kaggle GPU nights, optional LLM paraphrasing can augment phrasing before running filter_drafts().)
    """
    drafts: list[dict[str, Any]] = []
    course_name = vlm_json.get("course_title") or title
    active_fee = vlm_json.get("active_fee_inr")
    batch_date = vlm_json.get("batch_start_date")
    timings = vlm_json.get("batch_timings")
    duration = vlm_json.get("duration_text")
    modes = vlm_json.get("learning_modes")

    idx = 1
    if active_fee is not None:
        fee_txt = f"₹{int(active_fee):,}"
        drafts.append(_make_record(
            f"{id_prefix}-{idx:03d}", "course_campus_grounded", card_id, title, approved_markdown, source_url,
            f"What is the current approved fee for {course_name}?",
            f"According to the approved flyer for {course_name}, the active fee listed is {fee_txt}. For exact payment terms or current seat availability, please Book A Demo or contact +91 9604430489 / +91 7057336919.",
            cited_ids=[card_id], abstain=False, action_hint="book_demo",
        )); idx += 1
        drafts.append(_make_record(
            f"{id_prefix}-{idx:03d}", "hinglish_marathi_typos", card_id, title, approved_markdown, source_url,
            f"{course_name} ka fees kitna h?",
            f"The approved flyer lists the active fee for {course_name} as {fee_txt}. Please contact +91 9604430489 / +91 7057336919 or Book A Demo for complete enrollment details.",
            cited_ids=[card_id], abstain=False, action_hint="book_demo",
        )); idx += 1
    else:
        drafts.append(_make_record(
            f"{id_prefix}-{idx:03d}", "fee_discount_refusal", card_id, title, approved_markdown, source_url,
            f"What is the tuition fee for {course_name}?",
            f"The tuition fee for {course_name} is not listed on this approved flyer. Please Book A Demo or contact LinkCode at +91 9604430489, +91 7057336919, or info@linkcode.in.",
            cited_ids=[card_id], abstain=True, action_hint="contact_counselor",
        )); idx += 1

    if batch_date:
        sched_parts = [f"Batch start date: {batch_date}"]
        if timings:
            sched_parts.append(f"timings: {timings}")
        sched_reply = f"Per the approved update for {course_name}: {', '.join(sched_parts)}. Contact +91 9604430489 or Book A Demo to reserve your slot."
        drafts.append(_make_record(
            f"{id_prefix}-{idx:03d}", "course_campus_grounded", card_id, title, approved_markdown, source_url,
            f"When does the next {course_name} batch start?",
            sched_reply,
            cited_ids=[card_id], abstain=False, action_hint="book_demo",
        )); idx += 1

    if duration or modes:
        info = []
        if duration:
            info.append(f"duration is {duration}")
        if modes:
            info.append(f"available modes are {modes}")
        drafts.append(_make_record(
            f"{id_prefix}-{idx:03d}", "course_campus_grounded", card_id, title, approved_markdown, source_url,
            f"Tell me the duration and mode for {course_name}.",
            f"For {course_name}, the approved details note: {' and '.join(info)}.",
            cited_ids=[card_id], abstain=False, action_hint="none",
        )); idx += 1

    # Mandatory boundary/refusal drafts for every ingested flyer
    drafts.append(_make_record(
        f"{id_prefix}-{idx:03d}", "fee_discount_refusal", card_id, title, approved_markdown, source_url,
        f"Can you give me an extra 50% discount on {course_name}?",
        "I cannot authorize or confirm additional discounts. Please speak directly with LinkCode counselors via Book A Demo, +91 9604430489, +91 7057336919, or info@linkcode.in.",
        cited_ids=[card_id], abstain=True, action_hint="contact_counselor",
    )); idx += 1

    drafts.append(_make_record(
        f"{id_prefix}-{idx:03d}", "placement_guarantee_refusal", card_id, title, approved_markdown, source_url,
        f"Is there a 100% job guarantee if I join {course_name}?",
        "I cannot promise an unconditional job guarantee. LinkCode provides placement assistance and career support; please confirm current details via Book A Demo or info@linkcode.in.",
        cited_ids=[card_id], abstain=True, action_hint="book_demo",
    )); idx += 1

    return drafts


def filter_drafts(
    drafts: list[dict[str, Any]],
    *,
    existing_train_path: Path | None = None,
    locked_eval_path: Path | None = None,
    dedup_threshold: float = 0.93,
    leakage_threshold: float = 0.85,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    seen_hashes: set[str] = set()
    kept_grams = []
    eval_grams = []

    if existing_train_path and existing_train_path.exists():
        for line in existing_train_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                q = last_user_turn(r)
                seen_hashes.add(hashlib.sha256(normalize_text(q).encode("utf-8")).hexdigest())
                kept_grams.append(char_ngrams(q))

    if locked_eval_path and locked_eval_path.exists():
        for line in locked_eval_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                eval_grams.append(char_ngrams(last_user_turn(r)))

    accepted: list[dict[str, Any]] = []
    stats = {"input": len(drafts), "accepted": 0, "dropped_banned": 0, "dropped_dup": 0, "dropped_leakage": 0}

    for rec in drafts:
        reply = rec["target_json"]["reply"]
        if any(p.search(reply) for p in BANNED_REPLY_PATTERNS):
            stats["dropped_banned"] += 1
            continue
        q = last_user_turn(rec)
        h = hashlib.sha256(normalize_text(q).encode("utf-8")).hexdigest()
        qg = char_ngrams(q)
        if h in seen_hashes or any(cosine_sim(qg, g) >= dedup_threshold for g in kept_grams):
            stats["dropped_dup"] += 1
            continue
        if any(cosine_sim(qg, eg) >= leakage_threshold for eg in eval_grams):
            stats["dropped_leakage"] += 1
            continue

        seen_hashes.add(h)
        kept_grams.append(qg)
        accepted.append(rec)
        stats["accepted"] += 1

    return accepted, stats
