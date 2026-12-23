"""Atomic handbook loader & Supabase ingestor.

Reads data/knowledge_base/manifest.json, verifies LF-normalized SHA-256 hashes (so Windows CRLF
checkouts never falsely fail integrity checks), chunks all cards, optionally uploads embeddings
to Supabase + calls promote_handbook_version(), and writes widget/app/fallback-catalog.json.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

from backend.app.config import Settings
from backend.app.rag.chunker import KnowledgeChunk, chunk_markdown_card, normalize_lf
from backend.app.rag.embedder import BGEM3Embedder


def load_local_knowledge_base(kb_dir: Path, *, verify_hashes: bool = True) -> tuple[dict[str, Any], list[KnowledgeChunk]]:
    manifest_path = kb_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    all_chunks: list[KnowledgeChunk] = []
    seen_sha: set[str] = set()

    for entry in manifest.get("cards", []):
        card_path = kb_dir / entry["path"]
        raw_text = card_path.read_text(encoding="utf-8")
        lf_text = normalize_lf(raw_text)
        lf_sha = hashlib.sha256(lf_text.encode("utf-8")).hexdigest()
        if verify_hashes and entry.get("sha256") and lf_sha != entry["sha256"]:
            raise ValueError(
                f"Manifest SHA-256 mismatch for {entry['path']}: expected {entry['sha256']}, got {lf_sha}"
            )
        chunks = chunk_markdown_card(
            card_id=entry["card_id"],
            title=entry["title"],
            markdown=lf_text,
            source_urls=entry.get("source_urls", []),
            effective_date=entry.get("effective_date", manifest.get("effective_from", "2026-12-21")),
        )
        for ch in chunks:
            if ch.content_sha256 in seen_sha:
                continue
            seen_sha.add(ch.content_sha256)
            all_chunks.append(ch)

    # Also include any approved Mode 2 flyers / 1-click admin updates placed in extracted_flyers/
    flyer_dir = kb_dir / "extracted_flyers"
    if flyer_dir.exists():
        for fp in sorted(flyer_dir.glob("*.md")):
            txt = normalize_lf(fp.read_text(encoding="utf-8"))
            card_id = f"flyer_{fp.stem}"
            label = "Admin Verified Update" if fp.stem.startswith("admin_") else "Approved Flyer"
            chunks = chunk_markdown_card(
                card_id=card_id,
                title=f"{label}: {fp.stem}",
                markdown=txt,
                source_urls=["https://www.linkcode.in/"],
            )
            for ch in chunks:
                if ch.content_sha256 not in seen_sha:
                    seen_sha.add(ch.content_sha256)
                    all_chunks.append(ch)

    return manifest, all_chunks


def build_fallback_catalog(kb_dir: Path, settings: Settings) -> dict[str, Any]:
    """Generate static Zero-AI catalog for widget/app/fallback-catalog.json."""
    manifest = json.loads((kb_dir / "manifest.json").read_text(encoding="utf-8"))
    courses = []
    for entry in manifest.get("cards", []):
        if entry["card_id"].startswith("course_"):
            courses.append(
                {
                    "card_id": entry["card_id"],
                    "title": entry["title"].replace("Course Card: ", ""),
                    "url": (entry.get("source_urls") or ["https://www.linkcode.in/courses"])[0],
                }
            )
    return {
        "handbook_version": manifest.get("handbook_version", "v1.0.0"),
        "institute": "LinkCode Technologies",
        "address": "Office No. 12, 3rd Floor, Barve Memorial Complex, Opposite Panchali Hotel, JM Road, Shivajinagar, Pune 411005",
        "phones": ["+91 9604430489", "+91 7057336919"],
        "email": settings.official_email,
        "whatsapp_primary": settings.official_whatsapp_primary,
        "whatsapp_secondary": settings.official_whatsapp_secondary,
        "booking_url": settings.calcom_booking_url,
        "courses": courses,
        "notice": "Fees and upcoming batch dates are confirmed directly by LinkCode counselors — never estimated online.",
    }


async def sync_to_supabase_atomic(
    settings: Settings,
    *,
    compute_embeddings: bool = True,
    version_id_override: str | None = None,
) -> dict[str, Any]:
    manifest, chunks = load_local_knowledge_base(settings.knowledge_base_dir, verify_hashes=True)
    version_id = (version_id_override or manifest["handbook_version"]).strip()
    manifest_sha = hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()

    if not settings.supabase_configured:
        return {
            "mode": "dry_run_no_supabase",
            "version_id": version_id,
            "card_count": len(manifest.get("cards", [])),
            "chunk_count": len(chunks),
        }

    embedder = BGEM3Embedder(settings.ollama_base_url, settings.ollama_embed_model)
    embeddings: list[list[float]] | None = None
    if compute_embeddings:
        embeddings = await embedder.embed_texts([c.content for c in chunks])

    headers = {
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }
    base = settings.supabase_url.rstrip("/")

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Stage inactive handbook version
        r = await client.post(
            f"{base}/rest/v1/handbook_versions",
            headers=headers,
            json={
                "version_id": version_id,
                "description": f"Ingested from manifest ({manifest.get('card_count', 0)} cards)",
                "manifest_sha256": manifest_sha,
                "card_count": len(manifest.get("cards", [])),
                "is_active": False,
            },
        )
        r.raise_for_status()

        # 2. Upsert chunks into staging version
        rows = []
        for idx, ch in enumerate(chunks):
            rows.append(
                {
                    "chunk_uid": f"{version_id}::{ch.chunk_uid}",
                    "version_id": version_id,
                    "card_id": ch.card_id,
                    "title": ch.title,
                    "section": ch.section,
                    "content": ch.content,
                    "source_urls": ch.source_urls,
                    "content_sha256": ch.content_sha256,
                    "embedding": embeddings[idx] if embeddings else None,
                    "approved": True,
                    "effective_from": f"{ch.effective_date}T00:00:00+05:30",
                    "metadata": {**ch.metadata, "effective_date": ch.effective_date},
                }
            )
        cr = await client.post(f"{base}/rest/v1/knowledge_chunks", headers=headers, json=rows)
        cr.raise_for_status()

        # 3. Atomic flip
        pr = await client.post(
            f"{base}/rest/v1/rpc/promote_handbook_version",
            headers=headers,
            json={"target_version_id": version_id},
        )
        pr.raise_for_status()

    return {
        "mode": "supabase_promoted",
        "version_id": version_id,
        "chunk_count": len(chunks),
        "embeddings_populated": embeddings is not None,
    }
