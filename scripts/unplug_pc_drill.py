"""Chaos drill: simulate unreachable Ollama PC and verify FastAPI degrades safely to fallback reply."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app


def main() -> None:
    # Point Ollama to an unused local port to simulate PC/GPU unplugged
    cfg = Settings(
        ollama_base_url="http://127.0.0.1:19999",
        ollama_timeout_s=0.5,
        feature_enable_supabase=False,
        feature_enable_turnstile=False,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        resp = client.post(
            "/api/chat",
            json={"message": "What is the duration of Java Full Stack course?", "session_id": "drill_unplug_01"},
        )
        body = resp.json()
        print(json.dumps({"http_status": resp.status_code, **body}, indent=2))
        assert resp.status_code == 200
        assert body["degraded"] is True
        assert body["abstain"] is True
        assert "+91 9604430489" in body["reply"]
        print("PASS: Unplug-PC chaos drill returned safe verified fallback with zero hallucination.")


if __name__ == "__main__":
    main()
