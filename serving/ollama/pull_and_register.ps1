<#
.SYNOPSIS
  Download Linkcode-LLM GGUF from your private Hugging Face repo, register it in Ollama, and warm it up.
.EXAMPLE
  $env:HF_TOKEN="hf_xxx"
  .\serving\ollama\pull_and_register.ps1 -RepoId "org/linkcode-llm-private" -VersionTag "v1.0" -OllamaTag "linkcode-llm:v1"
#>
param(
    [Parameter(Mandatory=$true)][string]$RepoId,
    [string]$VersionTag = "v1.0",
    [string]$OllamaTag = "linkcode-llm:v1",
    [string]$Modelfile = "serving/ollama/Modelfile.linkcode-v1",
    [string]$OutDir = "training/outputs/linkcode-llm-v1-gguf"
)

$ErrorActionPreference = "Stop"

if (-not $env:HF_TOKEN) {
    throw "Set `$env:HF_TOKEN before pulling from the private Hugging Face repo."
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

python -c "from huggingface_hub import snapshot_download; snapshot_download(repo_id='$RepoId', allow_patterns='$VersionTag/*', local_dir='$OutDir', token='$env:HF_TOKEN')"
if ($LASTEXITCODE -ne 0) { throw "Hugging Face download failed." }

# Flatten downloaded subfolder if snapshot_download preserved $VersionTag/
$nested = Join-Path $OutDir $VersionTag
if (Test-Path $nested) {
    Get-ChildItem -Path $nested -File | Move-Item -Destination $OutDir -Force
}

Write-Host "Registering $OllamaTag using $Modelfile..."
ollama create $OllamaTag -f $Modelfile
if ($LASTEXITCODE -ne 0) { throw "ollama create failed." }

Write-Host "Warming up $OllamaTag and checking health..."
python serving/health_probe.py --model $OllamaTag
