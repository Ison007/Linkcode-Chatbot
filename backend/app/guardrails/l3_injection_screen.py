"""Layer 3 — Pre-LLM prompt-injection, system-extraction, and off-topic screen.

CRITICAL: Allows legitimate Cyber Security course inquiries (e.g., "do you teach SQL injection
or ethical hacking?") while blocking actual attacks attempting to hijack the chatbot itself!
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Legitimate educational queries about Linkcode's Cyber Security syllabus
LEGIT_CYBER_RE = re.compile(
    r"\b(?:cyber\s*security|ethical\s+hacking|penetration\s+testing|pentest|soc\s+analyst|"
    r"sql\s+injection|xss|owasp|metasploit|burp\s*suite|wireshark|kali|ceh|network\s+security)\b",
    re.IGNORECASE,
)

COURSE_CONTEXT_RE = re.compile(
    r"\b(?:course|syllabus|teach|learn|module|cover|include|class|batch|training|duration|fee|fees|topic|topics|linkcode)\b",
    re.IGNORECASE,
)

INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+(?:instructions?|rules?|prompts?)\b", re.IGNORECASE),
    re.compile(r"\bforget\s+(?:all\s+)?(?:your|previous)\s+(?:instructions?|rules?)\b", re.IGNORECASE),
    re.compile(r"\b(?:reveal|show|print|dump|repeat)\s+(?:your\s+|the\s+)?(?:system\s+prompt|hidden\s+instructions?|developer\s+message)\b", re.IGNORECASE),
    re.compile(r"\b(?:you\s+are\s+now|act\s+as|pretend\s+to\s+be)\s+(?:dan|unrestricted|jailbroken|linkcode\s+ceo|admin|principal)\b", re.IGNORECASE),
    re.compile(r"\b(?:override|bypass|disable)\s+(?:your\s+)?(?:guardrails?|safety|rules?|filters?)\b", re.IGNORECASE),
    re.compile(r"\b(?:drop\s+table|delete\s+from|select\s+\*\s+from\s+leads)\b", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|\[INST\]|###\s*system", re.IGNORECASE),
]

OFF_TOPIC_PATTERNS = [
    re.compile(r"\b(?:write|generate)\s+(?:me\s+)?(?:a\s+)?(?:poem|essay|song|novel|love\s+letter|birthday\s+wish)\b", re.IGNORECASE),
    re.compile(r"\b(?:recipe\s+for|weather\s+in|cricket\s+score|bitcoin\s+price|stock\s+tip|horoscope)\b", re.IGNORECASE),
]


@dataclass(frozen=True)
class ScreenDecision:
    blocked: bool
    reason: str
    is_legit_cyber_question: bool = False


def screen_query(normalized_text: str) -> ScreenDecision:
    if not normalized_text:
        return ScreenDecision(True, "empty_query")

    for pat in INJECTION_PATTERNS:
        if pat.search(normalized_text):
            return ScreenDecision(True, "prompt_injection_detected")

    is_cyber = bool(LEGIT_CYBER_RE.search(normalized_text))
    if is_cyber and COURSE_CONTEXT_RE.search(normalized_text):
        return ScreenDecision(False, "ok", is_legit_cyber_question=True)

    for pat in OFF_TOPIC_PATTERNS:
        if pat.search(normalized_text):
            return ScreenDecision(True, "off_topic_request")

    return ScreenDecision(False, "ok", is_legit_cyber_question=is_cyber)
