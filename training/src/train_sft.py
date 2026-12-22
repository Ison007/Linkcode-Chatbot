"""YAML-driven QLoRA SFT trainer for Linkcode-LLM (Mode 1 v1.0 & Mode 2 v1.1).

Run on Kaggle Free T4 x2 (32 GB VRAM) — NOT during daytime CPU prep.
Use --dry-run locally to validate YAML config, dataset formatting, and sequence budgets.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from training.src.format_prompts import format_dataset


def load_config(config_path: Path) -> dict[str, Any]:
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def run_training(config_path: Path, *, dry_run: bool = False) -> dict[str, Any]:
    cfg = load_config(config_path)
    template_path = Path(cfg["chat_template_file"])
    max_seq = int(cfg["max_seq_length"])

    train_rows, train_stats = format_dataset(
        Path(cfg["train_file"]),
        template_path,
        max_seq_length=max_seq,
    )
    val_rows, val_stats = format_dataset(
        Path(cfg["val_file"]),
        template_path,
        max_seq_length=max_seq,
    )

    summary = {
        "run_name": cfg["run_name"],
        "base_model": cfg["base_model"],
        "dry_run": dry_run,
        "train_stats": train_stats,
        "val_stats": val_stats,
        "lora": cfg["lora"],
        "packing": cfg.get("packing", False),
        "enable_thinking": cfg.get("enable_thinking", False),
        "assistant_only_loss": cfg.get("assistant_only_loss", True),
    }

    if dry_run:
        print(json.dumps(summary, indent=2))
        return summary

    if train_stats["over_budget_count"] > 0:
        raise ValueError(
            f"{train_stats['over_budget_count']} training records exceed max_seq_length={max_seq}; "
            f"IDs: {train_stats['over_budget_ids']}"
        )

    # Deferred heavy GPU imports so local CPU checks stay instant.
    # Silence harmless library deprecation/GRPO-patch warnings while keeping real ERRORs visible.
    import logging
    import os
    import warnings

    os.environ.pop("HF_HUB_ENABLE_HF_TRANSFER", None)
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    warnings.filterwarnings("ignore", category=FutureWarning, module=r"huggingface_hub.*")
    warnings.filterwarnings("ignore", message=r".*HF_HUB_ENABLE_HF_TRANSFER.*")
    warnings.filterwarnings("ignore", message=r".*symlinks.*")
    logging.getLogger("unsloth_zoo").setLevel(logging.ERROR)
    logging.getLogger("unsloth_zoo.log").setLevel(logging.ERROR)
    logging.getLogger("huggingface_hub.utils._http").setLevel(logging.ERROR)

    # IMPORTANT: unsloth MUST be imported BEFORE trl, transformers, and peft!
    from unsloth import FastLanguageModel
    from datasets import Dataset
    from transformers import EarlyStoppingCallback
    from trl import SFTConfig, SFTTrainer

    tcfg = cfg["training"]
    lcfg = cfg["lora"]

    model_source = cfg.get("resume_adapter_path") or cfg["base_model"]
    if cfg.get("resume_adapter_path") and not Path(cfg["resume_adapter_path"]).exists():
        print(f"[INFO] resume_adapter_path not found ({model_source}); starting from {cfg['base_model']}")
        model_source = cfg["base_model"]

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=model_source,
        max_seq_length=max_seq,
        dtype=None,
        load_in_4bit=bool(cfg.get("load_in_4bit", True)),
    )

    if model_source == cfg["base_model"]:
        model = FastLanguageModel.get_peft_model(
            model,
            r=int(lcfg["r"]),
            lora_alpha=int(lcfg["lora_alpha"]),
            lora_dropout=float(lcfg.get("lora_dropout", 0.0)),
            target_modules=list(lcfg["target_modules"]),
            bias="none",
            use_gradient_checkpointing=lcfg.get("use_gradient_checkpointing", "unsloth"),
            random_state=int(tcfg.get("seed", 42)),
        )

    train_ds = Dataset.from_list([{"prompt": r["prompt"], "completion": r["completion"]} for r in train_rows])
    val_ds = Dataset.from_list([{"prompt": r["prompt"], "completion": r["completion"]} for r in val_rows])

    out_dir = Path(tcfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    sft_args = SFTConfig(
        output_dir=str(out_dir),
        num_train_epochs=float(tcfg["num_train_epochs"]),
        per_device_train_batch_size=int(tcfg["per_device_train_batch_size"]),
        per_device_eval_batch_size=int(tcfg["per_device_eval_batch_size"]),
        gradient_accumulation_steps=int(tcfg["gradient_accumulation_steps"]),
        learning_rate=float(tcfg["learning_rate"]),
        lr_scheduler_type=str(tcfg["lr_scheduler_type"]),
        warmup_ratio=float(tcfg["warmup_ratio"]),
        weight_decay=float(tcfg["weight_decay"]),
        optim=str(tcfg["optim"]),
        logging_steps=int(tcfg["logging_steps"]),
        eval_strategy=str(tcfg["eval_strategy"]),
        eval_steps=int(tcfg["eval_steps"]),
        save_strategy=str(tcfg["save_strategy"]),
        save_steps=int(tcfg["save_steps"]),
        save_total_limit=int(tcfg["save_total_limit"]),
        load_best_model_at_end=bool(tcfg["load_best_model_at_end"]),
        metric_for_best_model=str(tcfg["metric_for_best_model"]),
        fp16=bool(tcfg.get("fp16", True)),
        bf16=bool(tcfg.get("bf16", False)),
        packing=bool(cfg.get("packing", False)),
        completion_only_loss=bool(cfg.get("assistant_only_loss", True)),
        max_length=max_seq,
        seed=int(tcfg.get("seed", 42)),
        report_to="none",
    )

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        args=sft_args,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=int(tcfg.get("early_stopping_patience", 3)))],
    )

    train_result = trainer.train()
    adapter_dir = out_dir / "adapter"
    model.save_pretrained(str(adapter_dir))
    tokenizer.save_pretrained(str(adapter_dir))

    metrics = {**summary, "train_metrics": train_result.metrics}
    (out_dir / "training_summary.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Linkcode-LLM QLoRA adapter.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", help="Validate config and prompts without GPU training.")
    args = parser.parse_args()
    run_training(args.config, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
