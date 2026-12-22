"""Validate manifest hashes and optionally ingest KB atomically into Supabase."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.config import settings
from backend.app.rag.ingestor import load_local_knowledge_base, sync_to_supabase_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify & ingest Linkcode knowledge base.")
    parser.add_argument("--dry-run", action="store_true", help="Verify LF SHA-256 hashes & chunk counts locally.")
    parser.add_argument("--no-embeddings", action="store_true", help="Skip BGE-M3 embedding computation.")
    args = parser.parse_args()

    if args.dry_run or not settings.supabase_configured:
        manifest, chunks = load_local_knowledge_base(settings.knowledge_base_dir, verify_hashes=True)
        print(
            json.dumps(
                {
                    "mode": "local_verify_only",
                    "handbook_version": manifest.get("handbook_version"),
                    "card_count": len(manifest.get("cards", [])),
                    "chunk_count": len(chunks),
                    "supabase_configured": settings.supabase_configured,
                },
                indent=2,
            )
        )
        return

    res = asyncio.run(sync_to_supabase_atomic(settings, compute_embeddings=not args.no_embeddings))
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
