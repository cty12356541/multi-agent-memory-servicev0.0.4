#Requires -Version 5.1
<#
.SYNOPSIS
  尽量自动起依赖与 API，并执行 Ultra 第二轮（smoke + mid-CRUD 探针 + 四相覆盖硬门）。
.DESCRIPTION
  1) 尝试 docker compose up -d（失败则忽略）
  2) 轮询 TCP：Redis/Postgres/Qdrant/Neo4j（各约 90s 超时）
  3) 释放 8000 端口并后台启动 uvicorn
  4) 等待 /api/v1/health
  5) 运行 run_ultra_depth_benchmark.py（报告写入 ai_optimization_loop/data/）
.EXAMPLE
  .\scripts\ops\run_ultra_round_auto.ps1
  .\scripts\ops\run_ultra_round_auto.ps1 -Port 8001
#>
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [int]$DbWaitSec = 90,
    [int]$HealthWaitSec = 90
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

function Test-TcpOpen {
    param([string]$HostName, [int]$PortNum, [int]$TimeoutMs = 800)
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $iar = $c.BeginConnect($HostName, $PortNum, $null, $null)
        if (-not $iar.AsyncWaitHandle.WaitOne($TimeoutMs)) { return $false }
        $c.EndConnect($iar)
        $c.Close()
        return $true
    }
    catch { return $false }
}

function Wait-TcpBatch {
    param(
        [hashtable]$Ports,  # name -> port
        [int]$DeadlineSec
    )
    $deadline = (Get-Date).AddSeconds($DeadlineSec)
    while ((Get-Date) -lt $deadline) {
        $all = $true
        foreach ($k in $Ports.Keys) {
            $p = $Ports[$k]
            if (-not (Test-TcpOpen -HostName "127.0.0.1" -PortNum $p)) { $all = $false; break }
        }
        if ($all) { return $true }
        Start-Sleep -Milliseconds 600
    }
    return $false
}

function Import-DotEnvFile {
    param([string]$Path)
    if (-not (Test-Path $Path)) { return }
    Get-Content $Path -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith("#")) { return }
        $i = $line.IndexOf("=")
        if ($i -lt 1) { return }
        $k = $line.Substring(0, $i).Trim()
        $v = $line.Substring($i + 1).Trim()
        if ($v.StartsWith('"') -and $v.EndsWith('"')) { $v = $v.Substring(1, $v.Length - 2) }
        [Environment]::SetEnvironmentVariable($k, $v, "Process")
    }
}

Write-Host "==> Repo: $RepoRoot"

Write-Host "==> Optional: docker compose up -d ..."
try {
    docker compose up -d 2>&1 | Out-Host
}
catch {
    Write-Host "    (docker skipped or failed: $($_.Exception.Message))"
}

Write-Host "==> Waiting for DB TCP ports (up to ${DbWaitSec}s) ..."
$ports = @{ redis = 6379; postgres = 5432; qdrant = 6333; neo4j = 7687 }
if (-not (Wait-TcpBatch -Ports $ports -DeadlineSec $DbWaitSec)) {
    Write-Host "WARN: not all DB ports are open; API may still start if you use remote hosts in .env" -ForegroundColor Yellow
}

Import-DotEnvFile (Join-Path $RepoRoot "configs\.env")

Write-Host "==> Stopping listeners on port $Port ..."
$ids = @(
    Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
    Select-Object -ExpandProperty OwningProcess -Unique
)
foreach ($procId in $ids) {
    if ($procId) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    }
}
Start-Sleep -Seconds 1

Write-Host "==> Starting uvicorn (background) ..."
$p = Start-Process -FilePath "python" -ArgumentList @(
    "-m", "uvicorn", "app.main:app", "--host", $BindHost, "--port", "$Port"
) -WorkingDirectory $RepoRoot -WindowStyle Hidden -PassThru

$base = "http://${BindHost}:$Port"
Write-Host "==> Waiting for $base/api/v1/health (up to ${HealthWaitSec}s) ..."
$deadline = (Get-Date).AddSeconds($HealthWaitSec)
$ok = $false
while ((Get-Date) -lt $deadline) {
    try {
        $r = Invoke-WebRequest -Uri "$base/api/v1/health" -UseBasicParsing -TimeoutSec 3
        if ($r.StatusCode -eq 200) {
            $ok = $true
            Write-Host "    OK"
            break
        }
    }
    catch {
        Start-Sleep -Milliseconds 500
    }
}
if (-not $ok) {
    Write-Host "ERROR: health check failed; stopping uvicorn pid=$($p.Id)" -ForegroundColor Red
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
    exit 1
}

$reportJson = Join-Path $RepoRoot "ai_optimization_loop\data\ultra_round2_latest.json"
$reportMd = Join-Path $RepoRoot "ai_optimization_loop\data\ultra_round2_latest.md"
$progressJson = Join-Path $RepoRoot "ai_optimization_loop\data\ultra_round2_progress.json"

Write-Host "==> Ultra round 2 (smoke + heatmap coverage) ..."
python -u (Join-Path $RepoRoot "scripts\benchmarks\run_ultra_depth_benchmark.py") `
    --base-url $base `
    --smoke --no-stream `
    --crud-probe-every-ops 1 `
    --require-heatmap-crud-coverage `
    --report-json $reportJson `
    --report-md $reportMd `
    --progress-json $progressJson

$code = $LASTEXITCODE
Write-Host "==> Benchmark exit code: $code"

Write-Host "==> Stopping uvicorn pid=$($p.Id) ..."
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue

if ($code -ne 0) {
    exit $code
}
Write-Host "==> Done. Reports: $reportJson" -ForegroundColor Green
exit 0
