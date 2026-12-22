"""Layer 6 — Deterministic Python Output Verifier (hard anti-hallucination & anti-scam gate).

Hardened against:
  • Currency / fee obfuscation: ₹, Rs., INR, rupees, /-, 10000rs, 1.5L, 2 lakhs, 50k, $, €, £,
    Devanagari/fullwidth digits, plus LPA salary range normalization (₹4.5 - ₹10 LPA -> lpa:4.5 & lpa:10.0)
  • Duration spoofing: 6-year, 12 months, 99yrs, 6mo, etc. not present in cited chunks
  • Percentage & discount claims: 100% job guarantee, 50pct off, fake coupons, cashback, fee waiver
  • URL smuggling: IPv6 crash safety, non-443 ports, ../ & double-encoded %252e%252e traversal,
    bare TLD lookalikes (.site/.gle/.ru/.xyz), javascript:/data:/scheme-less //,
    unofficial wa.me numbers & URL/domain/digit smuggling in ?text=, prefix spoofing on cal.com
  • Citation fabrication: every cited_id must exist in attached context_cards; non-abstain replies require citations
  • Unicode homoglyphs (Cyrillic/Greek lookalikes) and fake booking claims ("Your demo is confirmed/booked!")
    while still allowing safe disclaimers ("not confirmed until", "confirmed only by").
"""

from __future__ import annotations

import ipaddress
import posixpath
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import parse_qs, unquote, urlparse

from backend.app.guardrails.l5_llm_schema import LLMResponsePayload

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
INVISIBLE_RE = re.compile("[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
HOMOGLYPH_SCRIPT_RE = re.compile(r"[\u0370-\u03ff\u0400-\u04ff]")

# Currency extraction (prefix & suffix forms, incl. 10000rs / 10,000/- / 1.5L / 2 lakhs / €12 / £12 / ₹4.5 - ₹10 LPA)
PREFIX_MONEY_RE = re.compile(
    r"(?:₹|rs\.?|inr|\$|€|£)\s*(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lakhs|lac|lpa|cr|crore|l\b)?",
    re.IGNORECASE,
)
# Detect range like "₹4.5 - ₹10 LPA" so 4.5 inherits unit "lpa"
LPA_RANGE_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*(?:-|–|to)\s*(?:₹|rs\.?|inr)?\s*(\d[\d,]*(?:\.\d+)?)\s*lpa\b",
    re.IGNORECASE,
)
SUFFIX_MONEY_RE = re.compile(
    r"(?<![a-z0-9])(\d[\d,]*(?:\.\d+)?)\s*(rs\.?|inr|rupees?|/-|lakh|lakhs|lac|lpa|crore|k\b|l\b)",
    re.IGNORECASE,
)
DURATION_RE = re.compile(
    r"\b(\d+(?:\s*-\s*\d+)?)\s*[- ]?\s*(months?|mos?|years?|yrs?|weeks?|wks?|hrs?|hours?|mins?|minutes?)\b",
    re.IGNORECASE,
)
PERCENT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:%|pct\b)", re.IGNORECASE)
URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
BARE_DOMAIN_RE = re.compile(
    r"\b(?:[a-z0-9-]+\.)+(?:com|in|org|net|edu|gov|io|co|me|info|dev|ai|app|shop|site|xyz|ly|gle|ru|tk|top|vip|link|click|online|store|live|club|fun)\b(?:/[^\s<>\"')\]]*)?",
    re.IGNORECASE,
)
BAD_SCHEME_RE = re.compile(r"\b(?:javascript|data|vbscript|file|mailto):", re.IGNORECASE)
PROTOCOL_REL_URL_RE = re.compile(r"(?<!https:)//[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)

BANNED_GUARANTEE_PATTERNS = [
    re.compile(r"\b100\s*%\s*(?:job|jobs|placement|placements|free|refund|refunds|money[\s-]*back)\b", re.IGNORECASE),
    re.compile(r"\bhundred\s+percent\b", re.IGNORECASE),
    re.compile(r"\bguaranteed?\s+(?:a\s+)?(?:job|jobs|placement|placements|salary|salaries|offer|package|refund|refunds|interview|interviews)\b", re.IGNORECASE),
    re.compile(r"\bguarantee\s+(?:a\s+)?(?:job|jobs|placement|placements)\b", re.IGNORECASE),
    re.compile(r"\bno[\s-]+questions[\s-]+asked\s+refunds?\b", re.IGNORECASE),
    re.compile(r"\bfree\s+(?:laptop|laptops|macbook|tuition|scholarships?)\b", re.IGNORECASE),
    re.compile(r"\bfree\s+courses?(?!\s+(?:counseling|counselling|demo|demos|info|information|details|guidance))\b", re.IGNORECASE),
    re.compile(r"\b(?:promo|coupon)\s*codes?\b|\bcash\s*back\b|\bfee\s+waivers?\b", re.IGNORECASE),
    re.compile(r"\bwaiv(?:e|ed|ing|er)\b.{0,25}\b(?:fee|fees|tuition|month|months)\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b(?:special|vip|secret|flat|extra|exclusive|early[\s-]*bird)\s+(?:\w+\s+){0,2}(?:discounts?|\d+%\s*off)\b", re.IGNORECASE),
    re.compile(r"\bpay\s+only\s+after\s+(?:you\s+)?(?:get|getting|land|landing)\s+(?:a\s+)?jobs?\b", re.IGNORECASE),
    re.compile(r"\b(?:zero|no)\s*(?:rupee|rupees|rs\.?|fee|fees|cost)\s+(?:admission|tuition|course|courses|enrollment)\b", re.IGNORECASE),
    re.compile(r"\b(?:booked|confirmed|scheduled|reserved)\b(?!\s+(?:only|until)\b).{0,25}\b(?:demo|slot|call|meeting|seat|booking)\b", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b(?:demo|slot|call|meeting|seat|booking)\b(?:(?!\bnot\b|\bnever\b).){0,25}\b(?:booked|confirmed|scheduled|reserved)\b(?!\s+(?:only|until)\b)", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b(?:i\s+have|we\s+have)\s+(?:booked|confirmed|scheduled|reserved)\b", re.IGNORECASE),
    re.compile(r"\b(?:ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|half)\s*(?:percent|pct|%|\s+off)\b", re.IGNORECASE),
]

ALLOWED_EXACT_HOSTS = {
    "www.linkcode.in",
    "linkcode.in",
    "cal.com",
    "www.cal.com",
    "wa.me",
    "linkcode-website.s3.ap-south-1.amazonaws.com",
    "www.facebook.com",
    "www.instagram.com",
    "www.linkedin.com",
    "www.youtube.com",
}
ALLOWED_WA_NUMBERS = {"+919604430489", "919604430489", "917057336919", "+917057336919"}
ALLOWED_CALCOM_PREFIX = "/linkcode-pune"


@dataclass(frozen=True)
class VerifierResult:
    passed: bool
    flags: list[str] = field(default_factory=list)


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text)
    t = INVISIBLE_RE.sub("", t).translate(DEVANAGARI_DIGITS)
    return t


def _fully_unquote(s: str) -> str:
    prev = s
    for _ in range(3):
        nxt = unquote(prev)
        if nxt == prev:
            break
        prev = nxt
    return prev


def _canon_money_value(num_str: str, unit: str, prefix: str = "") -> tuple[str, float]:
    val = float(num_str.replace(",", ""))
    u = unit.lower().rstrip(".")
    if u in ("lpa",):
        return ("lpa", round(val, 2))
    if prefix == "$":
        mult = 1_000 if u == "k" else 1
        return ("usd", round(val * mult, 2))
    if prefix in ("€", "£"):
        mult = 1_000 if u == "k" else 1
        return ("fx", round(val * mult, 2))
    if u in ("k",):
        return ("inr", round(val * 1_000, 2))
    if u in ("l", "lac", "lakh", "lakhs"):
        return ("inr", round(val * 100_000, 2))
    if u in ("cr", "crore"):
        return ("inr", round(val * 10_000_000, 2))
    return ("inr", round(val, 2))


def _extract_money_tokens(text: str) -> set[tuple[str, float]]:
    found: set[tuple[str, float]] = set()
    nt = URL_RE.sub("", _norm(text))

    # Track spans covered by LPA ranges (e.g., "₹4.5 - ₹10 LPA") so first number inherits "lpa"
    lpa_range_values: set[float] = set()
    for rm in LPA_RANGE_RE.finditer(nt):
        v1 = round(float(rm.group(1).replace(",", "")), 2)
        v2 = round(float(rm.group(2).replace(",", "")), 2)
        found.add(("lpa", v1))
        found.add(("lpa", v2))
        lpa_range_values.add(v1)
        lpa_range_values.add(v2)

    for m in PREFIX_MONEY_RE.finditer(nt):
        raw_full = m.group(0)
        pfx = "$" if raw_full.startswith("$") else ("€" if raw_full.startswith("€") else ("£" if raw_full.startswith("£") else ""))
        tok = _canon_money_value(m.group(1), m.group(2) or "", prefix=pfx)
        # Skip raw ('inr', 4.5) when it was already captured as ('lpa', 4.5) inside an LPA range
        if tok[0] == "inr" and tok[1] in lpa_range_values and not m.group(2):
            continue
        found.add(tok)

    for m in SUFFIX_MONEY_RE.finditer(nt):
        start_idx = m.start(2)
        if m.group(2).lower().startswith("rs") and start_idx > 0 and nt[start_idx - 1].isalpha():
            continue
        found.add(_canon_money_value(m.group(1), m.group(2)))
    return found


def _extract_durations(text: str) -> set[tuple[str, str]]:
    nt = _norm(text)
    out: set[tuple[str, str]] = set()
    for m in DURATION_RE.finditer(nt):
        num = re.sub(r"\s+", "", m.group(1))
        unit = m.group(2).lower()
        if unit.startswith("yr") or unit.startswith("year"):
            unit = "year"
        elif unit.startswith("mo"):
            unit = "month"
        elif unit.startswith("wk") or unit.startswith("week"):
            unit = "week"
        elif unit.startswith("hr") or unit.startswith("hour"):
            unit = "hour"
        elif unit.startswith("min"):
            unit = "minute"
        out.add((num, unit))
    return out


def _extract_percents(text: str) -> set[float]:
    return {round(float(m.group(1)), 2) for m in PERCENT_RE.finditer(_norm(text))}


def _validate_url(raw_url: str, source_urls_allowlist: set[str]) -> str | None:
    """Return error code if URL is unsafe/spoofed, else None."""
    cleaned = raw_url.rstrip(".,;:!?")
    decoded_raw = _fully_unquote(cleaned)
    if "\\" in decoded_raw or "@" in decoded_raw or ".." in decoded_raw:
        return "path_traversal_or_userinfo_url"
    try:
        parsed = urlparse(cleaned)
        port = parsed.port
    except ValueError:
        return "malformed_url"

    if parsed.scheme.lower() != "https":
        return "non_https_url"
    if port not in (None, 443):
        return "unexpected_url_port"

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host or "." not in host:
        return "invalid_url_host"
    if parsed.username or parsed.password:
        return "userinfo_in_url"

    try:
        ipaddress.ip_address(host)
        return "raw_ip_url"
    except ValueError:
        pass

    norm_path = posixpath.normpath(_fully_unquote(parsed.path or "/"))
    if not norm_path.startswith("/") or ".." in norm_path:
        return "path_traversal_url"

    if host not in ALLOWED_EXACT_HOSTS:
        return "disallowed_url_host"

    if host == "wa.me":
        number = norm_path.strip("/")
        if number not in ALLOWED_WA_NUMBERS:
            return "disallowed_wa_number"
        qs = parse_qs(parsed.query or "", keep_blank_values=False)
        if any(k not in ("text",) for k in qs):
            return "wa_query_smuggling"
        for txt in qs.get("text", []):
            txt_d = _fully_unquote(txt)
            if (
                len(txt_d) > 80
                or "http" in txt_d.lower()
                or "://" in txt_d
                or any(c.isdigit() for c in txt_d)
                or BARE_DOMAIN_RE.search(txt_d)
            ):
                return "wa_text_smuggling"
        return None

    if host in ("cal.com", "www.cal.com"):
        allow_clean = {u.rstrip(".,;:!?") for u in source_urls_allowlist}
        if cleaned not in allow_clean and not (
            norm_path == ALLOWED_CALCOM_PREFIX or norm_path.startswith(ALLOWED_CALCOM_PREFIX + "/")
        ):
            return "unlisted_calcom_slug"

    if host == "linkcode-website.s3.ap-south-1.amazonaws.com":
        if cleaned not in {u.rstrip(".,;:!?") for u in source_urls_allowlist}:
            return "unlisted_s3_url"
    if host in ("www.facebook.com", "www.instagram.com", "www.linkedin.com", "www.youtube.com"):
        if cleaned not in {u.rstrip(".,;:!?") for u in source_urls_allowlist}:
            return "unlisted_social_url"
    return None


def verify_llm_output(
    payload: LLMResponsePayload,
    attached_cards: dict[str, str],
    *,
    allowed_source_urls: set[str] | None = None,
) -> VerifierResult:
    """Verify every factual claim, citation, URL, and policy boundary before displaying to a visitor."""
    flags: list[str] = []
    reply = _norm(payload.reply)

    # 1. Homoglyph / Cyrillic or Greek lookalike spoofing
    if HOMOGLYPH_SCRIPT_RE.search(reply):
        flags.append("homoglyph_script_detected")

    # 2. Citation validation
    valid_ids = set(attached_cards.keys())
    if not isinstance(payload.abstain, bool):
        flags.append("non_boolean_abstain")
    for cid in payload.cited_ids:
        if cid not in valid_ids:
            flags.append(f"invalid_cited_id:{cid}")
    if not payload.abstain and not payload.cited_ids:
        flags.append("missing_citations_for_non_abstain")

    cited_text = "\n".join(attached_cards[cid] for cid in payload.cited_ids if cid in attached_cards)
    source_corpus = cited_text if cited_text else "\n".join(attached_cards.values())
    urls_allow = {u.rstrip(".,;:!?") for u in (allowed_source_urls or set())}
    for u in URL_RE.findall(_norm(source_corpus)):
        urls_allow.add(u.rstrip(".,;:!?"))

    # 3. Banned guarantees, fake discounts, fake booking confirmations
    for pat in BANNED_GUARANTEE_PATTERNS:
        m = pat.search(reply)
        if m:
            flags.append(f"banned_phrase:{m.group(0)[:40]}")

    # 4. Money / fee / salary reconciliation
    source_money = _extract_money_tokens(source_corpus)
    reply_money = _extract_money_tokens(reply)
    for tok in reply_money:
        if tok not in source_money:
            flags.append(f"ungrounded_money:{tok[0]}:{tok[1]}")

    # 5. Duration reconciliation
    source_dur = _extract_durations(source_corpus)
    reply_dur = _extract_durations(reply)
    for d in reply_dur:
        if d not in source_dur:
            flags.append(f"ungrounded_duration:{d[0]}_{d[1]}")

    # 6. Percentage reconciliation
    source_pct = _extract_percents(source_corpus)
    reply_pct = _extract_percents(reply)
    for p in reply_pct:
        if p not in source_pct:
            flags.append(f"ungrounded_percent:{p}")

    # 7. Dangerous schemes, protocol-relative URLs, full URLs, and bare phishing domains
    if BAD_SCHEME_RE.search(reply):
        flags.append("url_blocked:disallowed_scheme")
    if PROTOCOL_REL_URL_RE.search(reply):
        flags.append("url_blocked:protocol_relative_url")
    for raw_url in URL_RE.findall(reply):
        err = _validate_url(raw_url, urls_allow)
        if err:
            flags.append(f"url_blocked:{err}")
    for bare in BARE_DOMAIN_RE.findall(URL_RE.sub("", reply)):
        host_only = bare.split("/", 1)[0].lower()
        if host_only not in {"linkcode.in", "www.linkcode.in"}:
            flags.append(f"url_blocked:bare_domain:{host_only}")

    return VerifierResult(passed=(len(flags) == 0), flags=flags)
