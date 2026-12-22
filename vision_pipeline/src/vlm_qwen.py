"""Qwen3-VL / Qwen2.5-VL dynamic-resolution flyer reader (offline admin/Kaggle only).

Defers torch/transformers model loading until explicit call so zero heavy downloads happen at import time.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_VLM_MODEL = "Qwen/Qwen3-VL-4B-Instruct"
DEFAULT_PROMPT_FILE = Path("vision_pipeline/prompts/vlm_flyer_extract.txt")
JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


def extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = JSON_BLOCK_RE.search(cleaned)
        if not m:
            raise ValueError(f"VLM output did not contain a valid JSON object: {cleaned[:200]!r}")
        return json.loads(m.group(0))


def run_qwen_vl_extract(
    image_path: Path,
    *,
    model_name: str = DEFAULT_VLM_MODEL,
    prompt_path: Path = DEFAULT_PROMPT_FILE,
    max_new_tokens: int = 768,
) -> dict[str, Any]:
    try:
        import torch
        from qwen_vl_utils import process_vision_info
        from transformers import AutoModelForImageTextToText, AutoProcessor
    except ImportError as exc:
        raise RuntimeError(
            "VLM dependencies missing. Run inside Kaggle T4 x2 or the isolated vision venv."
        ) from exc

    prompt_text = prompt_path.read_text(encoding="utf-8")
    processor = AutoProcessor.from_pretrained(model_name)
    model = AutoModelForImageTextToText.from_pretrained(
        model_name,
        torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
        device_map="auto" if torch.cuda.is_available() else "cpu",
    )

    messages = [
        {
            "role": "user",
            "content": [
                {"type": "image", "image": f"file://{image_path.resolve()}"},
                {"type": "text", "text": prompt_text},
            ],
        }
    ]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    image_inputs, video_inputs = process_vision_info(messages)
    inputs = processor(
        text=[text],
        images=image_inputs,
        videos=video_inputs,
        padding=True,
        return_tensors="pt",
    ).to(model.device)

    out_ids = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    trimmed = [o[len(i) :] for i, o in zip(inputs.input_ids, out_ids)]
    decoded = processor.batch_decode(trimmed, skip_special_tokens=True)[0]
    return extract_json_object(decoded)
