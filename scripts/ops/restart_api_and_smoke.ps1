#Requires -Version 5.1
<#
.SYNOPSIS
  释放 8000 端口、后台启动 uvicorn、等待健康检查、运行 SSE 黑盒脚本与部分单元测试。
.EXAMPLE
  .\scripts\ops\restart_api_and_smoke.ps1
  .\scripts\ops\restart_api_and_smoke.ps1 -Port 8001 -BindHost 127.0.0.1
#>
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1"
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

Write-Host "==> Stopping listeners on port $Port ..."
$ids = @(
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
)
foreach ($procId in $ids) {
    if ($procId) {
        Write-Host "    Stop-Process $procId"
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep -Seconds 1

Write-Host "==> Starting uvicorn (background) ..."
$pyPath = Join-Path $RepoRoot "src"
Start-Process -FilePath "python" -ArgumentList @(
    "-m", "uvicorn", "memory_service.main:app", "--host", $BindHost, "--port", "$Port"
) -WorkingDirectory $pyPath -WindowStyle Hidden

$base = "http://${BindHost}:$Port"
Write-Host "==> Waiting for $base/api/v1/health ..."
$deadline = (Get-Date).AddSeconds(45)
$ok = $false
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-WebRequest -Uri "$base/api/v1/health" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) {
            $ok = $true
            Write-Host "    OK $($r.Content)"
            break
        }
    }
    catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ok) {
    Write-Host "ERROR: health check failed" -ForegroundColor Red
    exit 1
}

Write-Host "==> SSE client ..."
python scripts/integration/test_memory_sse_client.py --base-url $base --read-timeout 120
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: SSE client exit $LASTEXITCODE" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "==> pytest (unit, quick) ..."
python -m pytest tests/unit/test_request_interpreter.py tests/unit/test_recall_service_mid_term.py -q --tb=line
if ($LASTEXITCODE -ne 0) {
    Write-Host "WARN: pytest exit $LASTEXITCODE" -ForegroundColor Yellow
}

Write-Host "==> Done. API still running on $base (stop manually or rerun script)." -ForegroundColor Green
