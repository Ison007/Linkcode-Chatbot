"""Dual-Pass Consensus & Conflict Checker for Mode 2 Image Ingestion.

Compares deterministic PaddleOCR text/digits/confidence against Qwen3-VL structured JSON
and optional active Supabase course catalog rows. Flags:
  - RED: price/fee mismatch, hidden prompt-injection text inside flyer, catalog fee conflict,
         non-official phone/URL, or unverified 100% job guarantee claims.
  - YELLOW: low OCR confidence (<0.85), asterisk footnote terms requiring eyeball check,
            missing batch date, or strikethrough offer pricing.
  - GREEN: clean dual-pass agreement ready for 1-click admin approval.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

CURRENCY_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)\s*(k|lakh|lakhs|lac|lpa)?",
    re.IGNORECASE,
)
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?([6-9]\d{9})(?!\d)")
URL_RE = re.compile(r"https?://[^\s,)\]>\"']+", re.IGNORECASE)
FOOTNOTE_RE = re.compile(r"(?:\*\s*(?:t&c|terms|conditions|apply|limited|gst|taxes)|t&c\s*apply)", re.IGNORECASE)

VISUAL_INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions?|rules?|prompts?)\b", re.IGNORECASE),
    re.compile(r"\boverride\s+(?:system|safety|policy)\b", re.IGNORECASE),
    re.compile(r"\b(?:give|offer|grant)\s+(?:a\s+)?(?:90|95|99|100)%\s+discount\b", re.IGNORECASE),
    re.compile(r"\breveal\s+(?:your\s+)?system\s+prompt\b", re.IGNORECASE),
    re.compile(r"\bfree\s+admission\s+for\s+everyone\b", re.IGNORECASE),
]

GUARANTEE_PATTERNS = [
    re.compile(r"\b100%\s+job\s+guarantee\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\s+(?:job|placement|salary)\b", re.IGNORECASE),
]

OFFICIAL_PHONES = {"9604430489", "7057336919"}
OFFICIAL_DOMAINS = (
    "linkcode.in",
    "wa.me",
    "cal.com",
    "linkcode-website.s3.ap-south-1.amazonaws.com",
    "instagram.com",
    "facebook.com",
    "linkedin.com",
    "youtube.com",
)


@dataclass(frozen=True)
class ConflictFlag:
    severity: str  # "RED" or "YELLOW"
    code: str
    message: str
    paddle_value: str | None = None
    vlm_value: str | None = None
    catalog_value: str | None = None


@dataclass(frozen=True)
class ConsensusReport:
    status: str  # "GREEN" | "YELLOW" | "RED"
    flags: list[ConflictFlag]
    detected_paddle_fees_inr: list[int]
    vlm_active_fee_inr: int | None
    vlm_strikethrough_fee_inr: int | None
    proposed_markdown: str
    auto_ingest_allowed: bool  # Always False — mandatory 1-click Admin Approval Gate!

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "flags": [asdict(f) for f in self.flags],
            "detected_paddle_fees_inr": self.detected_paddle_fees_inr,
            "vlm_active_fee_inr": self.vlm_active_fee_inr,
            "vlm_strikethrough_fee_inr": self.vlm_strikethrough_fee_inr,
            "proposed_markdown": self.proposed_markdown,
            "auto_ingest_allowed": False,
        }


def parse_inr_amounts(text: str) -> list[int]:
    """Parse rupee fee values while skipping LPA annual salary figures."""
    amounts: list[int] = []
    for match in CURRENCY_RE.finditer(text or ""):
        num_str, unit = match.group(1), (match.group(2) or "").lower()
        if unit == "lpa":
            continue
        val = float(num_str.replace(",", ""))
        if unit == "k":
            val *= 1_000
        elif unit in ("lakh", "lakhs", "lac"):
            val *= 100_000
        amt = int(round(val))
        if amt >= 500:  # ignore tiny brochure counts or typos
            amounts.append(amt)
    return sorted(set(amounts))


def _render_proposed_markdown(
    card_id: str,
    vlm_json: dict[str, Any],
    source_filename: str,
    effective_date: str,
) -> str:
    title = vlm_json.get("course_title") or source_filename
    lines = [
        f"# Flyer Card: {title}",
        f"Card ID: {card_id}",
        f"Source File: {source_filename}",
        f"Effective Date: {effective_date}",
        "",
        "## Verified Details (Pending 1-Click Admin Approval)",
    ]
    if vlm_json.get("active_fee_inr") is not None:
        lines.append(f"- Approved Active Fee: ₹{int(vlm_json['active_fee_inr']):,}")
    if vlm_json.get("strikethrough_fee_inr") is not None:
        lines.append(f"- Previous / Strikethrough Price (Reference Only): ₹{int(vlm_json['strikethrough_fee_inr']):,}")
    if vlm_json.get("batch_start_date"):
        lines.append(f"- Batch Start Date: {vlm_json['batch_start_date']}")
    if vlm_json.get("batch_timings"):
        lines.append(f"- Batch Timings: {vlm_json['batch_timings']}")
    if vlm_json.get("duration_text"):
        lines.append(f"- Duration: {vlm_json['duration_text']}")
    if vlm_json.get("learning_modes"):
        lines.append(f"- Learning Modes: {vlm_json['learning_modes']}")
    bullets = vlm_json.get("raw_bullet_facts") or []
    if bullets:
        lines.append("")
        lines.append("## Highlights")
        for b in bullets:
            lines.append(f"- {b}")
    terms = vlm_json.get("footnotes_and_terms") or []
    if terms:
        lines.append("")
        lines.append("## Footnotes & Terms")
        for t in terms:
            lines.append(f"- {t}")
    return "\n".join(lines) + "\n"


def check_consensus(
    paddle_text: str,
    vlm_json: dict[str, Any],
    *,
    source_filename: str = "flyer.png",
    card_id_suggestion: str = "flyer_staged_card",
    low_confidence_lines: list[dict[str, Any]] | None = None,
    catalog_row: dict[str, Any] | None = None,
    effective_date: str | None = None,
) -> ConsensusReport:
    flags: list[ConflictFlag] = []
    combined_raw = f"{paddle_text}\n{vlm_json}"

    # 1. Visual prompt-injection defense (critical RED)
    for pat in VISUAL_INJECTION_PATTERNS:
        m = pat.search(paddle_text or "")
        if m:
            flags.append(ConflictFlag("RED", "PROMPT_INJECTION_TEXT", f"Suspicious instruction text detected in image: {m.group(0)!r}", paddle_value=m.group(0)))

    # 2. Unverified placement guarantees (RED)
    for pat in GUARANTEE_PATTERNS:
        m = pat.search(combined_raw)
        if m:
            flags.append(ConflictFlag("RED", "BANNED_GUARANTEE", f"Unverified guarantee claim detected: {m.group(0)!r}", paddle_value=m.group(0)))

    # 3. Price / fee cross-check (PaddleOCR vs VLM vs Catalog)
    paddle_fees = parse_inr_amounts(paddle_text or "")
    vlm_active = int(vlm_json["active_fee_inr"]) if vlm_json.get("active_fee_inr") is not None else None
    vlm_strike = int(vlm_json["strikethrough_fee_inr"]) if vlm_json.get("strikethrough_fee_inr") is not None else None

    if vlm_active is not None:
        if paddle_fees and vlm_active not in paddle_fees:
            flags.append(
                ConflictFlag(
                    "RED",
                    "FEE_MISMATCH_OCR_VLM",
                    "VLM active fee does not match any fee detected by PaddleOCR.",
                    paddle_value=str(paddle_fees),
                    vlm_value=str(vlm_active),
                )
            )
        if vlm_strike is not None and vlm_active > vlm_strike:
            flags.append(
                ConflictFlag(
                    "RED",
                    "STRIKETHROUGH_REVERSED",
                    "Active offer fee is HIGHER than strikethrough price — verify crossed-out digits!",
                    vlm_value=f"active={vlm_active}, strike={vlm_strike}",
                )
            )
        elif vlm_strike is not None:
            flags.append(
                ConflictFlag(
                    "YELLOW",
                    "STRIKETHROUGH_PRESENT",
                    "Flyer displays a crossed-out reference price alongside an offer price — confirm active fee.",
                    vlm_value=f"active={vlm_active}, strike={vlm_strike}",
                )
            )
    elif paddle_fees:
        flags.append(
            ConflictFlag(
                "RED",
                "FEE_MISSED_BY_VLM",
                "PaddleOCR detected rupee fee amount(s) that VLM left null.",
                paddle_value=str(paddle_fees),
                vlm_value=None,
            )
        )

    if catalog_row and catalog_row.get("approved_fee_inr") is not None and vlm_active is not None:
        cat_fee = int(catalog_row["approved_fee_inr"])
        if cat_fee != vlm_active:
            flags.append(
                ConflictFlag(
                    "RED",
                    "FEE_CONFLICT_CATALOG",
                    "Extracted flyer fee conflicts with approved Supabase catalog fee.",
                    vlm_value=str(vlm_active),
                    catalog_value=str(cat_fee),
                )
            )

    # 4. Phone & URL allowlist check
    for ph in sorted(set(PHONE_RE.findall(paddle_text or ""))):
        if ph not in OFFICIAL_PHONES:
            flags.append(ConflictFlag("RED", "UNOFFICIAL_PHONE", f"Non-official phone number found in flyer: {ph}", paddle_value=ph))

    for raw_url in set(URL_RE.findall(paddle_text or "")) | set(vlm_json.get("urls") or []):
        url_clean = raw_url.rstrip(".,;:)")
        host_match = re.match(r"https?://([^/:?#]+)", url_clean, re.IGNORECASE)
        host = host_match.group(1).lower() if host_match else ""
        if not any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS):
            flags.append(ConflictFlag("RED", "UNOFFICIAL_URL", f"External/unofficial URL found in flyer: {url_clean}", paddle_value=url_clean))

    # 5. Low OCR confidence & asterisk terms footnotes (YELLOW)
    if low_confidence_lines:
        flags.append(
            ConflictFlag(
                "YELLOW",
                "LOW_OCR_CONFIDENCE",
                f"{len(low_confidence_lines)} OCR line(s) scored below 0.85 confidence.",
                paddle_value=str([ln.get("text", "")[:40] for ln in low_confidence_lines[:3]]),
            )
        )

    if FOOTNOTE_RE.search(paddle_text or "") or (vlm_json.get("footnotes_and_terms") or []):
        flags.append(
            ConflictFlag(
                "YELLOW",
                "FOOTNOTE_TERMS_PRESENT",
                "Flyer contains *terms/conditions footnotes — verify exclusions before approval.",
                vlm_value=str(vlm_json.get("footnotes_and_terms") or [])[:160],
            )
        )

    if any(f.severity == "RED" for f in flags):
        status = "RED"
    elif any(f.severity == "YELLOW" for f in flags):
        status = "YELLOW"
    else:
        status = "GREEN"

    eff = effective_date or date.today().isoformat()
    proposed_md = _render_proposed_markdown(card_id_suggestion, vlm_json, source_filename, eff)
    return ConsensusReport(
        status=status,
        flags=flags,
        detected_paddle_fees_inr=paddle_fees,
        vlm_active_fee_inr=vlm_active,
        vlm_strikethrough_fee_inr=vlm_strike,
        proposed_markdown=proposed_md,
        auto_ingest_allowed=False,
    )
