"""Prompt formatter & token-length auditor for Linkcode-LLM Mode 1 / v1.1 SFT.

Uses training/configs/qwen3_chat_template.jinja with thinking mode explicitly OFF so
training sequences match live Ollama inference 1:1. Safe to run on CPU (--dry-run).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from jinja2 import Template


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_chat_template(template_path: Path) -> Template:
    return Template(template_path.read_text(encoding="utf-8"))


def render_messages(
    messages: list[dict[str, str]],
    template: Template,
    *,
    add_generation_prompt: bool = False,
    force_empty_think_tag: bool = False,
) -> str:
    return template.render(
        messages=messages,
        add_generation_prompt=add_generation_prompt,
        force_empty_think_tag=force_empty_think_tag,
    )


def format_record(
    record: dict[str, Any],
    template: Template,
    *,
    force_empty_think_tag: bool = False,
) -> dict[str, Any]:
    messages = record["messages"]
    if len(messages) < 3 or messages[0]["role"] != "system" or messages[-1]["role"] != "assistant":
        raise ValueError(f"Record {record.get('id')} has invalid message structure")

    # Verify target assistant message parses strictly as JSON before training
    assistant_raw = messages[-1]["content"]
    parsed = json.loads(assistant_raw)
    for key in ("reply", "cited_ids", "abstain", "action_hint"):
        if key not in parsed:
            raise ValueError(f"Record {record.get('id')} missing assistant key {key!r}")

    prompt_text = render_messages(
        messages[:-1],
        template,
        add_generation_prompt=True,
        force_empty_think_tag=force_empty_think_tag,
    )
    completion_text = assistant_raw + "<|im_end|>\n"
    full_text = prompt_text + completion_text
    approx_tokens = math.ceil(len(full_text) / 3.5)

    return {
        "id": record["id"],
        "category": record.get("category", "unknown"),
        "prompt": prompt_text,
        "completion": completion_text,
        "text": full_text,
        "char_len": len(full_text),
        "approx_tokens": approx_tokens,
    }


def format_dataset(
    input_path: Path,
    template_path: Path,
    *,
    max_seq_length: int = 6144,
    force_empty_think_tag: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    template = load_chat_template(template_path)
    records = load_jsonl(input_path)
    formatted = [
        format_record(rec, template, force_empty_think_tag=force_empty_think_tag)
        for rec in records
    ]
    toks = sorted(r["approx_tokens"] for r in formatted)
    over_budget = [r["id"] for r in formatted if r["approx_tokens"] > max_seq_length]
    stats = {
        "input_file": str(input_path),
        "record_count": len(formatted),
        "approx_tokens_min": toks[0] if toks else 0,
        "approx_tokens_p50": toks[len(toks) // 2] if toks else 0,
        "approx_tokens_p90": toks[int(len(toks) * 0.9)] if toks else 0,
        "approx_tokens_max": toks[-1] if toks else 0,
        "max_seq_length": max_seq_length,
        "over_budget_count": len(over_budget),
        "over_budget_ids": over_budget[:10],
    }
    return formatted, stats


def build_assistant_only_labels(
    prompt_ids: list[int],
    full_ids: list[int],
    *,
    ignore_index: int = -100,
) -> list[int]:
    """Mask prompt tokens with -100 so cross-entropy trains ONLY on assistant JSON output."""
    if len(prompt_ids) >= len(full_ids):
        raise ValueError("prompt_ids length must be strictly less than full_ids length")
    return [ignore_index] * len(prompt_ids) + list(full_ids[len(prompt_ids) :])


def main() -> None:
    parser = argparse.ArgumentParser(description="Format and audit SFT prompts (CPU-safe).")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--template", type=Path, default=Path("training/configs/qwen3_chat_template.jinja"))
    parser.add_argument("--max-seq-length", type=int, default=6144)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    formatted, stats = format_dataset(args.input, args.template, max_seq_length=args.max_seq_length)
    print(json.dumps(stats, indent=2))

    if args.output and not args.dry_run:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in formatted) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
