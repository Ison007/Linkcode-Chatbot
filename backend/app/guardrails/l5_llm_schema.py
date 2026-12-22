"""Layer 5 — Strict Pydantic v2 schema contract for Linkcode-LLM JSON responses."""

from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

ActionHint = Literal[
    "none",
    "book_demo",
    "contact_counselor",
    "whatsapp",
    "download_syllabus",
    "hire_from_us",
    "careers",
]


class LLMResponsePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    reply: str = Field(..., min_length=10, max_length=1600)
    cited_ids: list[str] = Field(default_factory=list)
    abstain: bool
    action_hint: ActionHint


OLLAMA_JSON_SCHEMA = {
    "type": "object",
    "required": ["reply", "cited_ids", "abstain", "action_hint"],
    "additionalProperties": False,
    "properties": {
        "reply": {"type": "string", "minLength": 10},
        "cited_ids": {"type": "array", "items": {"type": "string"}},
        "abstain": {"type": "boolean"},
        "action_hint": {
            "type": "string",
            "enum": [
                "none",
                "book_demo",
                "contact_counselor",
                "whatsapp",
                "download_syllabus",
                "hire_from_us",
                "careers",
            ],
        },
    },
}


def parse_llm_json(raw_text: str) -> tuple[LLMResponsePayload | None, str | None]:
    if not raw_text:
        return None, "empty_llm_output"
    if "<think>" in raw_text.lower() or "</think>" in raw_text.lower():
        return None, "leaked_think_tag"
    try:
        data = json.loads(raw_text.strip())
    except json.JSONDecodeError as exc:
        return None, f"invalid_json:{exc.msg}"
    if not isinstance(data, dict):
        return None, "json_not_object"
    try:
        return LLMResponsePayload.model_validate(data), None
    except ValidationError as exc:
        return None, f"schema_violation:{exc.error_count()}"
