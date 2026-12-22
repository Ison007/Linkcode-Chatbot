"""Structure-aware Markdown chunker for Linkcode knowledge cards.

Preserves tables and section boundaries, targets 250–400 words with ~15% overlap,
and stamps `Course/Card Title | Section | Effective Date` metadata onto every chunk.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
CARD_ID_RE = re.compile(r"^Card ID:\s*(.+)$", re.MULTILINE)
EFFECTIVE_RE = re.compile(r"^Effective Date:\s*(.+)$", re.MULTILINE)
SOURCE_URL_RE = re.compile(r"https?://[^\s,]+")


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_uid: str
    card_id: str
    title: str
    section: str
    content: str
    source_urls: list[str]
    effective_date: str
    content_sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _split_blocks(text: str) -> list[str]:
    """Split markdown into atomic blocks so tables/bullet groups never split mid-row."""
    blocks: list[str] = []
    current: list[str] = []
    in_table = False
    for line in text.splitlines():
        stripped = line.strip()
        is_table_line = stripped.startswith("|") and stripped.endswith("|")
        if is_table_line:
            if not in_table and current:
                blocks.append("\n".join(current).strip())
                current = []
            in_table = True
            current.append(line)
            continue
        if in_table:
            blocks.append("\n".join(current).strip())
            current = []
            in_table = False
        if not stripped:
            if current:
                blocks.append("\n".join(current).strip())
                current = []
        else:
            current.append(line)
    if current:
        blocks.append("\n".join(current).strip())
    return [b for b in blocks if b]


def chunk_markdown_card(
    card_id: str,
    title: str,
    markdown: str,
    *,
    source_urls: list[str] | None = None,
    effective_date: str = "2026-12-21",
    target_words: int = 320,
    max_words: int = 420,
    overlap_words: int = 45,
) -> list[KnowledgeChunk]:
    clean_md = normalize_lf(markdown).strip()
    if not clean_md:
        return []

    eff_match = EFFECTIVE_RE.search(clean_md)
    eff_date = eff_match.group(1).strip() if eff_match else effective_date
    urls = list(source_urls or [])
    if not urls:
        for line in clean_md.splitlines()[:8]:
            if line.lower().startswith("source url"):
                urls.extend(SOURCE_URL_RE.findall(line))

    sections: list[tuple[str, str]] = []
    sec_name = "Overview"
    buf: list[str] = []
    for line in clean_md.splitlines():
        m = HEADING_RE.match(line)
        if m and m.group(1) == "##":
            if buf:
                sections.append((sec_name, "\n".join(buf).strip()))
                buf = []
            sec_name = m.group(2).strip()
        else:
            buf.append(line)
    if buf:
        sections.append((sec_name, "\n".join(buf).strip()))

    chunks: list[KnowledgeChunk] = []
    seq = 1
    for sec, sec_body in sections:
        if not sec_body:
            continue
        blocks = _split_blocks(sec_body)
        window: list[str] = []
        win_words = 0

        def flush() -> None:
            nonlocal seq
            if not window:
                return
            body = "\n\n".join(window).strip()
            stamped = f"{title} | {sec} | Effective: {eff_date}\n{body}"
            digest = hashlib.sha256(stamped.encode("utf-8")).hexdigest()
            uid = f"{card_id}__s{seq:02d}__{digest[:8]}"
            chunks.append(
                KnowledgeChunk(
                    chunk_uid=uid,
                    card_id=card_id,
                    title=title,
                    section=sec,
                    content=stamped,
                    source_urls=urls,
                    effective_date=eff_date,
                    content_sha256=digest,
                    metadata={"word_count": len(body.split()), "seq": seq},
                )
            )
            seq += 1

        for blk in blocks:
            bw = len(blk.split())
            if window and (win_words + bw > max_words or (win_words >= target_words and bw > 40)):
                flush()
                # Carry ~overlap_words from the tail block(s) for continuity
                tail_words: list[str] = []
                for prev in reversed(window):
                    pw = prev.split()
                    if len(tail_words) + len(pw) <= overlap_words:
                        tail_words = pw + tail_words
                    else:
                        break
                window = [" ".join(tail_words)] if tail_words else []
                win_words = len(tail_words)
            window.append(blk)
            win_words += bw
        flush()

    return chunks
