"""Lightweight hardware & runtime probe (CPU, RAM, disk, optional GPU, Python packages).

Runs in <1s without downloading any model weights.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from importlib import util
from pathlib import Path

CHECK_PACKAGES = [
    "fastapi",
    "pydantic",
    "httpx",
    "uvicorn",
    "pytest",
    "ruff",
    "rank_bm25",
    "fastmcp",
    "cv2",
    "PIL",
    "fitz",
    "unsloth",
    "peft",
    "trl",
    "bitsandbytes",
    "paddleocr",
    "docling",
    "ollama",
]


def _get_ram_gb() -> float | None:
    try:
        if os.name == "nt":
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"],
                text=True,
                timeout=4,
            ).strip()
            return round(int(out) / (1024**3), 1)
        if hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            size = os.sysconf("SC_PAGE_SIZE")
            return round((pages * size) / (1024**3), 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None


def _get_gpu() -> str:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return "none (CPU-only; run QLoRA/VLM training on Kaggle T4/P100 at night)"
    try:
        out = subprocess.check_output(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            text=True,
            timeout=4,
        ).strip()
        return out or "nvidia-smi empty"
    except (OSError, subprocess.SubprocessError):
        return "nvidia-smi error"


def main() -> None:
    disk = shutil.disk_usage(Path.cwd())
    report = {
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "cpu_count": os.cpu_count(),
        "ram_gb": _get_ram_gb(),
        "disk_free_gb": round(disk.free / (1024**3), 1),
        "gpu": _get_gpu(),
        "ollama_installed": shutil.which("ollama") is not None,
        "packages": {pkg: (util.find_spec(pkg) is not None) for pkg in CHECK_PACKAGES},
        "recommended_feature_flags": {
            "FEATURE_ENABLE_RERANKER": False,
            "FEATURE_ENABLE_NLI": False,
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
