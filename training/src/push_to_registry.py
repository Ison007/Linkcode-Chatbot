"""Upload GGUF binaries, LoRA adapters, and eval reports to a PRIVATE Hugging Face Hub repository.

Kaggle wipes ephemeral disk on shutdown — run immediately after GGUF export passes eval gates.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path


def push_artifacts(
    repo_id: str,
    version_tag: str,
    artifact_dir: Path,
    eval_report: Path | None = None,
    *,
    dry_run: bool = False,
) -> None:
    token = os.getenv("HF_TOKEN")
    files = [p for p in sorted(artifact_dir.rglob("*")) if p.is_file()]
    if eval_report and eval_report.exists():
        files.append(eval_report)

    if dry_run:
        print(f"[DRY-RUN] Would upload {len(files)} file(s) to PRIVATE repo {repo_id}@{version_tag}:")
        for p in files:
            print(f"  - {p} ({p.stat().st_size} bytes)")
        return

    if not token:
        raise RuntimeError("HF_TOKEN environment variable is required for private Hub upload.")

    from huggingface_hub import HfApi

    api = HfApi(token=token)
    api.create_repo(repo_id=repo_id, repo_type="model", private=True, exist_ok=True)
    api.upload_folder(
        repo_id=repo_id,
        folder_path=str(artifact_dir),
        path_in_repo=version_tag,
        repo_type="model",
        commit_message=f"Upload Linkcode-LLM {version_tag} artifacts",
    )
    if eval_report and eval_report.exists():
        api.upload_file(
            repo_id=repo_id,
            path_or_fileobj=str(eval_report),
            path_in_repo=f"{version_tag}/{eval_report.name}",
            repo_type="model",
            commit_message=f"Upload eval report for {version_tag}",
        )
    print(f"Uploaded private artifacts to https://huggingface.co/{repo_id} ({version_tag})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Push versioned artifacts to private HF Hub repo.")
    parser.add_argument("--repo-id", default=os.getenv("HF_PRIVATE_REPO", ""))
    parser.add_argument("--version-tag", required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--eval-report", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.repo_id:
        raise SystemExit("Provide --repo-id or set HF_PRIVATE_REPO.")
    push_artifacts(args.repo_id, args.version_tag, args.artifact_dir, args.eval_report, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
