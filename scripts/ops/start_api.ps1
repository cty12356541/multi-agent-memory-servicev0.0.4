#Requires -Version 5.1
<#
.SYNOPSIS
  Start the Memory Service FastAPI process (API only).

.DESCRIPTION
  Does not embed LLM endpoints, models, DB hosts, or Qdrant paths — those come from
  configs/*.json and configs/.env via app.core.config when the app loads.

  Optional bind overrides (process only, not business config):
    API_HOST  default 0.0.0.0
    API_PORT  default 8000

.EXAMPLE
  .\scripts\ops\start_api.ps1

.EXAMPLE
  $env:API_PORT = "8001"; .\scripts\ops\start_api.ps1
#>
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Error "python not found on PATH. Activate your venv or install Python."
}

$showHost = if ($env:API_HOST) { $env:API_HOST } else { "0.0.0.0" }
$showPort = if ($env:API_PORT) { $env:API_PORT } else { "8000" }
Write-Host "Repo: $RepoRoot" -ForegroundColor Gray
Write-Host "Bind: http://${showHost}:${showPort}  (override with API_HOST / API_PORT)" -ForegroundColor Gray
Write-Host "Business config: configs/*.json + configs/.env (not set by this script)" -ForegroundColor Cyan
Write-Host ""

$env:PYTHONPATH = Join-Path $RepoRoot "src"
python -m memory_service
