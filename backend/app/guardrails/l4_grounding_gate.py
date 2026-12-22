"""Layer 4 — Pre-LLM grounding gate (0 match = instant deterministic abstention, zero GPU spend)."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.rag.retriever import RetrievalResult

OFFICIAL_FALLBACK_REPLY = (
    "I'd be happy to help you get the exact answer to that! For the latest details, "
    "please book a free demo call below or reach out to our Pune team at +91 9604430489 / "
    "+91 7057336919 or info@linkcode.in (JM Road, Shivajinagar, Pune 411005)."
)


@dataclass(frozen=True)
class GroundingDecision:
    passed: bool
    reason: str
    fallback_reply: str = ""


def check_grounding(result: RetrievalResult) -> GroundingDecision:
    if not result.passed_cutoff or not result.chunks:
        return GroundingDecision(
            passed=False,
            reason="no_relevant_context_cards",
            fallback_reply=OFFICIAL_FALLBACK_REPLY,
        )
    return GroundingDecision(passed=True, reason="ok")
