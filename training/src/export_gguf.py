"""Merge LoRA adapter and export 4-bit GGUF (Q4_K_M) with SHA-256 integrity manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_gguf_header(path: Path) -> bool:
    """GGUF v2/v3 binaries always begin with the ASCII magic bytes b'GGUF'."""
    with path.open("rb") as fh:
        return fh.read(4) == b"GGUF"


def export_gguf(config_path: Path, adapter_dir: Path | None = None, *, dry_run: bool = False) -> dict:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    exp = cfg["export"]
    src_adapter = adapter_dir or (Path(cfg["training"]["output_dir"]) / "adapter")
    out_dir = Path(exp["gguf_output_dir"])
    quant = str(exp.get("quantization_method", "q4_k_m"))
    max_seq = int(cfg["max_seq_length"])

    plan = {
        "run_name": cfg["run_name"],
        "adapter_dir": str(src_adapter),
        "output_dir": str(out_dir),
        "quantization_method": quant,
        "target_filename": exp["artifact_filename"],
        "dry_run": dry_run,
    }
    if dry_run:
        print(json.dumps(plan, indent=2))
        return plan

    from unsloth import FastLanguageModel

    out_dir.mkdir(parents=True, exist_ok=True)
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(src_adapter),
        max_seq_length=max_seq,
        dtype=None,
        load_in_4bit=True,
    )
    model.save_pretrained_gguf(str(out_dir), tokenizer, quantization_method=quant)

    gguf_files = sorted(out_dir.glob("*.gguf"))
    if not gguf_files:
        raise RuntimeError(f"No .gguf file produced in {out_dir}")

    artifact = gguf_files[0]
    target = out_dir / exp["artifact_filename"]
    if artifact != target:
        artifact.rename(target)
        artifact = target

    if not verify_gguf_header(artifact):
        raise RuntimeError(f"Exported file {artifact} failed GGUF magic header check")

    manifest = {
        **plan,
        "size_bytes": artifact.stat().st_size,
        "sha256": sha256_file(artifact),
    }
    (out_dir / "gguf_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge LoRA adapter and export Q4_K_M GGUF.")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--adapter-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    export_gguf(args.config, args.adapter_dir, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
