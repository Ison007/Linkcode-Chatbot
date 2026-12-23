<#
.SYNOPSIS
  Build portable Windows Linkcode-Chatbot-Portable bundle (EXE + configs + KB + UIs + optional GGUF).
  Excludes heavy GPU training deps (torch/unsloth/transformers/trl) so the EXE stays small & fast!
#>
param(
    [switch]$SkipModelCopy
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RepoRoot

$ReleaseDir = Join-Path $RepoRoot "release\Linkcode-Chatbot-Portable"
$BuildDir = Join-Path $RepoRoot "build\pyinstaller"
$DistDir = Join-Path $RepoRoot "dist\pyinstaller"

Write-Host "=== 1. Cleaning old build artifacts ==="
foreach ($d in @($BuildDir, $DistDir, $ReleaseDir)) {
    if (Test-Path $d) { Remove-Item -Recurse -Force $d }
}
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

Write-Host "=== 2. Building Linkcode-Chatbot.exe with PyInstaller ==="
python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --console `
    --name "Linkcode-Chatbot" `
    --workpath $BuildDir `
    --distpath $DistDir `
    --specpath $BuildDir `
    --paths $RepoRoot `
    --paths (Join-Path $RepoRoot "data\scripts") `
    --hidden-import scrub_and_dedupe `
    --collect-submodules backend `
    --collect-submodules mcp_servers `
    --collect-submodules vision_pipeline `
    --hidden-import uvicorn.logging `
    --hidden-import uvicorn.loops.auto `
    --hidden-import uvicorn.protocols.http.auto `
    --hidden-import uvicorn.protocols.websockets.auto `
    --hidden-import uvicorn.lifespan.on `
    --hidden-import httpx `
    --hidden-import pydantic_settings `
    --exclude-module torch `
    --exclude-module torchvision `
    --exclude-module torchaudio `
    --exclude-module transformers `
    --exclude-module datasets `
    --exclude-module unsloth `
    --exclude-module unsloth_zoo `
    --exclude-module trl `
    --exclude-module peft `
    --exclude-module bitsandbytes `
    --exclude-module accelerate `
    --exclude-module tensorflow `
    --exclude-module scipy `
    --exclude-module matplotlib `
    --exclude-module sklearn `
    --exclude-module pandas `
    --exclude-module jupyter `
    --exclude-module IPython `
    --exclude-module pytest `
    (Join-Path $RepoRoot "packaging\launcher.py")

if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "=== 3. Assembling portable folder ==="
Copy-Item (Join-Path $DistDir "Linkcode-Chatbot.exe") (Join-Path $ReleaseDir "Linkcode-Chatbot.exe") -Force
Copy-Item (Join-Path $RepoRoot ".env.example") (Join-Path $ReleaseDir ".env.example") -Force

# Copy runtime asset directories (editable on disk — admin 1-click changes persist!)
foreach ($rel in @("widget", "admin_ui", "serving", "evals\reports", "data\knowledge_base", "data\scripts", "data\eval_locked", "data\training\mode1_sft", "training\configs", "docs")) {
    $src = Join-Path $RepoRoot $rel
    $dst = Join-Path $ReleaseDir $rel
    if (Test-Path $src) {
        New-Item -ItemType Directory -Force -Path (Split-Path $dst -Parent) | Out-Null
        Copy-Item $src $dst -Recurse -Force
    }
}
New-Item -ItemType Directory -Force -Path (Join-Path $ReleaseDir "data\raw_flyers") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $ReleaseDir "data\training\mode2_auto_drafts") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $ReleaseDir "models") | Out-Null

# Remove any stray __pycache__ or private raw flyers from bundle
Get-ChildItem $ReleaseDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem (Join-Path $ReleaseDir "data\knowledge_base\extracted_flyers") -File -Filter "admin_*.md" -ErrorAction SilentlyContinue | Remove-Item -Force
Remove-Item (Join-Path $ReleaseDir "data\knowledge_base\admin_overrides.json") -Force -ErrorAction SilentlyContinue

if (-not $SkipModelCopy) {
    $gguf = Join-Path $RepoRoot "training\outputs\linkcode-llm-v1-gguf\linkcode-llm-v1-q4_k_m.gguf"
    if (Test-Path $gguf) {
        Write-Host "=== 4. Copying fine-tuned 2.33 GB GGUF into models\ ==="
        Copy-Item $gguf (Join-Path $ReleaseDir "models\linkcode-llm-v1-q4_k_m.gguf") -Force
        $manifest = Join-Path $RepoRoot "training\outputs\linkcode-llm-v1-gguf\gguf_manifest.json"
        if (Test-Path $manifest) {
            Copy-Item $manifest (Join-Path $ReleaseDir "models\gguf_manifest.json") -Force
        }
    } else {
        Write-Host "[WARN] GGUF not found at $gguf — copy it manually into release\Linkcode-Chatbot-Portable\models\"
    }
}

$quickTxt = @"
LINKCODE CHATBOT (PORTABLE WINDOWS EDITION)
===========================================
1. Install Ollama (free, one-time): https://ollama.com/download
2. Double-click Linkcode-Chatbot.exe
   - First run automatically creates a fresh .env with private random ADMIN_API_TOKEN & OPS_ADMIN_TOKEN
     (printed in the black console window and saved in .env).
   - If models\linkcode-llm-v1-q4_k_m.gguf is present, it auto-registers 'linkcode-llm:v1' in Ollama!
   - Your browser opens automatically at http://127.0.0.1:8000/widget/
3. Admin Console (1-click course timings, fees, announcements, Cal.com, Supabase RAG, flyers):
   http://127.0.0.1:8000/admin/
4. Optional Cal.com / Supabase Free setup: open .env in Notepad, fill keys, restart the .exe.
   Full manual: docs\08_exe_repo_and_modules_guide.md
5. Stop anytime: close the console window or press Ctrl + C.
"@
$quickTxt | Set-Content -Path (Join-Path $ReleaseDir "HOW_TO_RUN.txt") -Encoding UTF8

Write-Host "=== 5. Bundle complete! ==="
$exeMB = [math]::Round((Get-Item (Join-Path $ReleaseDir "Linkcode-Chatbot.exe")).Length / 1MB, 1)
$totGB = [math]::Round(((Get-ChildItem $ReleaseDir -Recurse -File | Measure-Object -Property Length -Sum).Sum) / 1GB, 2)
Write-Host "EXE size    : $exeMB MB"
Write-Host "Folder size : $totGB GB"
Write-Host "Output path : $ReleaseDir"
