"""Pre-flight Ollama health & strict JSON latency probe (run after registering GGUF)."""

from __future__ import annotations

import argparse
import json
import time

import httpx


SCHEMA = {
    "type": "object",
    "required": ["reply", "cited_ids", "abstain", "action_hint"],
    "properties": {
        "reply": {"type": "string"},
        "cited_ids": {"type": "array", "items": {"type": "string"}},
        "abstain": {"type": "boolean"},
        "action_hint": {"type": "string"},
    },
}


def probe(base_url: str, model: str, timeout_s: float = 10.0) -> dict:
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "format": SCHEMA,
        "options": {"temperature": 0.0, "num_predict": 160},
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are LinkCode Technologies' AI admissions assistant. "
                    "Reply ONLY with valid JSON: reply, cited_ids, abstain, action_hint."
                ),
            },
            {"role": "user", "content": "What is the tuition fee for Java Full Stack?"},
        ],
    }
    t0 = time.perf_counter()
    with httpx.Client(timeout=timeout_s) as client:
        tags = client.get(f"{base_url.rstrip('/')}/api/tags")
        tags.raise_for_status()
        resp = client.post(f"{base_url.rstrip('/')}/api/chat", json=payload)
        resp.raise_for_status()
    latency_ms = int((time.perf_counter() - t0) * 1000)
    content = resp.json().get("message", {}).get("content", "")
    parsed = json.loads(content)
    required = {"reply", "cited_ids", "abstain", "action_hint"}
    ok = required.issubset(parsed.keys()) and "<think>" not in content
    return {"ok": ok, "model": model, "latency_ms": latency_ms, "response": parsed}


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe local Ollama server health and JSON schema compliance.")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="linkcode-llm:v1")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    result = probe(args.base_url, args.model, args.timeout)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if not result["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
