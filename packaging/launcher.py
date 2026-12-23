"""Portable Windows EXE launcher for Linkcode-LLM Chatbot.

Runs from any folder containing:
  • Linkcode-Chatbot.exe
  • data/knowledge_base/, widget/, admin_ui/, serving/, training/configs/system_prompt.txt
  • .env.example (auto-generates a fresh .env with UNIQUE random admin tokens on first launch!)
  • Optional: models/linkcode-llm-v1-q4_k_m.gguf (auto-registered into Ollama on first launch!)

Flags:
  --self-check   Validate portable bundle layout & exit 0 without binding ports.
  --no-browser   Start server without auto-opening a browser tab.
  --port <int>   Override APP_PORT (default 8000).
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


BASE_DIR = _base_dir()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

DEFAULT_GGUF_NAME = "linkcode-llm-v1-q4_k_m.gguf"
TARGET_OLLAMA_MODEL = "linkcode-llm:v1"


def _load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def _ensure_env_file(base_dir: Path) -> bool:
    """Create a fresh .env with unique random secrets on first launch. Returns True if newly created."""
    env_path = base_dir / ".env"
    if env_path.exists():
        return False
    template = base_dir / ".env.example"
    if not template.exists():
        return False
    hmac_sec = secrets.token_hex(32)
    admin_tok = secrets.token_hex(24)
    ops_tok = secrets.token_hex(24)
    lines = []
    for raw in template.read_text(encoding="utf-8").splitlines():
        if raw.startswith("HMAC_SECRET="):
            lines.append(f"HMAC_SECRET={hmac_sec}")
        elif raw.startswith("ADMIN_API_TOKEN="):
            lines.append(f"ADMIN_API_TOKEN={admin_tok}")
        elif raw.startswith("OPS_ADMIN_TOKEN="):
            lines.append(f"OPS_ADMIN_TOKEN={ops_tok}")
        else:
            lines.append(raw)
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "=" * 68)
    print("FIRST-RUN SETUP COMPLETE — created fresh .env with random tokens!")
    print(f"  File            : {env_path}")
    print(f"  ADMIN_API_TOKEN : {admin_tok}")
    print(f"  OPS_ADMIN_TOKEN : {ops_tok}")
    print("  (Keep these private — paste them inside /admin/ to unlock edits.)")
    print("=" * 68 + "\n")
    return True


def _ollama_reachable(base_url: str, timeout_s: float = 2.0) -> list[str] | None:
    try:
        r = httpx.get(f"{base_url.rstrip('/')}/api/tags", timeout=timeout_s)
        r.raise_for_status()
        return [str(m.get("name", "")) for m in r.json().get("models", [])]
    except Exception:
        return None


def _ensure_ollama_and_model(base_dir: Path, ollama_url: str, model_tag: str) -> subprocess.Popen | None:
    proc: subprocess.Popen | None = None
    models = _ollama_reachable(ollama_url)
    if models is None:
        ollama_exe = shutil.which("ollama")
        if not ollama_exe:
            print("[WARN] Ollama is not installed on this PC yet.")
            print("       Install free from https://ollama.com/download for live AI replies.")
            print("       Until then, Catalog Mode, Courses, Demo Links & Admin UI still work!\n")
            return None
        print("[INFO] Starting local Ollama server...")
        proc = subprocess.Popen(
            [ollama_exe, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(15):
            time.sleep(1.0)
            models = _ollama_reachable(ollama_url)
            if models is not None:
                break
        if models is None:
            print("[WARN] Ollama did not answer on 127.0.0.1:11434 yet. Continuing in Catalog Mode.\n")
            return proc

    has_model = any(m == model_tag or m.startswith(model_tag + ":") for m in models)
    if has_model:
        print(f"[OK] Ollama model '{model_tag}' is ready!")
        return proc

    gguf_candidates = [
        base_dir / "models" / DEFAULT_GGUF_NAME,
        base_dir / "training" / "outputs" / "linkcode-llm-v1-gguf" / DEFAULT_GGUF_NAME,
    ]
    gguf_path = next((p for p in gguf_candidates if p.exists()), None)
    ollama_exe = shutil.which("ollama")
    if gguf_path and ollama_exe:
        print(f"[INFO] First-time model setup: registering '{model_tag}' from {gguf_path.name} ...")
        sys_prompt_path = base_dir / "training" / "configs" / "system_prompt.txt"
        sys_prompt = (
            sys_prompt_path.read_text(encoding="utf-8").strip()
            if sys_prompt_path.exists()
            else "You are LinkCode Technologies' AI admissions assistant."
        )
        portable_mf = base_dir / "models" / "Modelfile.portable"
        portable_mf.parent.mkdir(parents=True, exist_ok=True)
        # Forward slashes prevent Windows backslash escape issues inside Ollama Modelfiles
        gguf_fwd = gguf_path.resolve().as_posix()
        portable_mf.write_text(
            f'FROM "{gguf_fwd}"\n'
            "PARAMETER temperature 0.0\n"
            "PARAMETER top_p 1.0\n"
            "PARAMETER repeat_penalty 1.05\n"
            "PARAMETER num_ctx 6144\n"
            "PARAMETER num_predict 420\n"
            'PARAMETER stop "<|im_end|>"\n'
            'PARAMETER stop "<|endoftext|>"\n'
            f'SYSTEM """{sys_prompt}"""\n'
            'TEMPLATE """{{- range .Messages }}\n'
            "<|im_start|>{{ .Role }}\n"
            "{{ .Content }}<|im_end|>\n"
            "{{ end }}<|im_start|>assistant\n"
            '"""\n',
            encoding="utf-8",
        )
        res = subprocess.run([ollama_exe, "create", model_tag, "-f", str(portable_mf)], check=False)
        if res.returncode == 0:
            print(f"[OK] Registered '{model_tag}' successfully!\n")
        else:
            print(f"[WARN] 'ollama create' exited {res.returncode}. Check Ollama logs.\n")
    else:
        print(f"[INFO] Model '{model_tag}' not found in Ollama and {DEFAULT_GGUF_NAME} not found in models/.")
        print(f"       Drop {DEFAULT_GGUF_NAME} into: {base_dir / 'models'}")
        print("       Then restart Linkcode-Chatbot.exe to auto-register it.\n")
    return proc


def _open_browser_when_ready(host: str, port: int) -> None:
    url = f"http://{host}:{port}"
    for _ in range(40):
        time.sleep(0.5)
        try:
            r = httpx.get(f"{url}/api/health", timeout=1.5)
            if r.status_code == 200:
                webbrowser.open(f"{url}/widget/")
                return
        except Exception:
            continue


def _run_self_check(base_dir: Path) -> int:
    required = [
        base_dir / "data" / "knowledge_base" / "manifest.json",
        base_dir / "widget" / "app" / "index.html",
        base_dir / "admin_ui" / "index.html",
        base_dir / "training" / "configs" / "system_prompt.txt",
        base_dir / ".env.example",
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        print("SELF-CHECK FAILED — missing:", missing)
        return 1
    from backend.app.main import create_app
    from backend.app.config import Settings

    cfg = Settings(feature_enable_supabase=False, feature_enable_turnstile=False)
    app = create_app(cfg)
    print(f"SELF-CHECK OK — base_dir={base_dir}, routes={len(app.routes)}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Linkcode-Chatbot Portable Launcher")
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=None)
    args = parser.parse_args()

    os.chdir(BASE_DIR)
    if args.self_check:
        raise SystemExit(_run_self_check(BASE_DIR))

    _ensure_env_file(BASE_DIR)
    _load_env_file(BASE_DIR / ".env")

    host = os.getenv("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = args.port or int(os.getenv("APP_PORT", "8000"))
    ollama_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    model_tag = os.getenv("OLLAMA_MODEL", TARGET_OLLAMA_MODEL)

    print("=" * 68)
    print("  LinkCode Technologies — Local Grounded AI Chatbot (v1.0)")
    print("=" * 68)
    print(f"  Folder        : {BASE_DIR}")
    print(f"  Chat Widget   : http://{host}:{port}/widget/")
    print(f"  Admin Console : http://{host}:{port}/admin/")
    print(f"  Health API    : http://{host}:{port}/api/health")
    print("  Stop Server   : Press Ctrl + C (or close this window)")
    print("=" * 68 + "\n")

    ollama_proc = _ensure_ollama_and_model(BASE_DIR, ollama_url, model_tag)

    import uvicorn
    from backend.app.main import app

    if not args.no_browser:
        t = threading.Thread(target=_open_browser_when_ready, args=(host, port), daemon=True)
        t.start()

    try:
        uvicorn.run(app, host=host, port=port, log_level="info")
    finally:
        if ollama_proc is not None and ollama_proc.poll() is None:
            print("\n[INFO] Stopping child Ollama server...")
            ollama_proc.terminate()


if __name__ == "__main__":
    main()
