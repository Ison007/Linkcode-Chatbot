"""Export static Zero-AI course catalog to widget/app/fallback-catalog.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.config import settings
from backend.app.rag.ingestor import build_fallback_catalog


def main() -> None:
    catalog = build_fallback_catalog(settings.knowledge_base_dir, settings)
    out_path = settings.fallback_catalog_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(catalog['courses'])} courses, handbook={catalog['handbook_version']})")


if __name__ == "__main__":
    main()
