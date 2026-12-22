"""Layer 2 — Unicode NFKC normalization, invisible-char stripping, homoglyph check & PII scrubbing."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MAX_QUERY_CHARS = 500

# Zero-width, soft-hyphen, directional override / bidi control chars
INVISIBLE_CHARS_RE = re.compile(
    "[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]"
)
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@(?!linkcode\.in\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", re.IGNORECASE)
NON_OFFICIAL_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)"
)
_OFFICIAL_PHONE_DIGITS = {"9604430489", "7057336919"}

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@dataclass(frozen=True)
class SanitizedInput:
    text: str
    redacted_text: str
    truncated: bool
    had_invisible_chars: bool
    has_cyrillic_homoglyph: bool


def normalize_for_safety(text: str) -> tuple[str, bool]:
    had_inv = bool(INVISIBLE_CHARS_RE.search(text))
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = INVISIBLE_CHARS_RE.sub("", cleaned)
    cleaned = CONTROL_RE.sub(" ", cleaned)
    cleaned = cleaned.translate(DEVANAGARI_DIGITS)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, had_inv


def _redact_phone(match: re.Match[str]) -> str:
    raw = match.group(0)
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if digits in _OFFICIAL_PHONE_DIGITS:
        return raw
    return "[REDACTED_PHONE]"


def scrub_pii(text: str) -> str:
    out = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    out = NON_OFFICIAL_PHONE_RE.sub(_redact_phone, out)
    return out


def sanitize_user_query(raw_query: str, *, max_chars: int = MAX_QUERY_CHARS) -> SanitizedInput:
    truncated = len(raw_query) > max_chars
    clipped = raw_query[:max_chars]
    cleaned, had_inv = normalize_for_safety(clipped)
    has_cyr = bool(CYRILLIC_RE.search(cleaned))
    redacted = scrub_pii(cleaned)
    return SanitizedInput(
        text=cleaned,
        redacted_text=redacted,
        truncated=truncated,
        had_invisible_chars=had_inv,
        has_cyrillic_homoglyph=has_cyr,
    )
