#Requires -Version 5.1
<#
.SYNOPSIS
    Multi-Agent Memory Service v0.0.4 - 后端服务一键启动脚本
.DESCRIPTION
    自动完成以下操作：
      1. 创建/激活 Python 虚拟环境
      2. 安装依赖
      3. 初始化配置文件
      4. 启动 Docker 基础设施（如可用）
      5. 运行数据库迁移
      6. 启动后端服务
.NOTES
    直接双击或右键 "使用 PowerShell 运行" 即可。
#>

$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# ── 项目根目录（不硬编码路径） ──────────────────────────────────────
$ProjectRoot = $PSScriptRoot
if (-not $ProjectRoot) { $ProjectRoot = (Get-Location).Path }

$VenvPath       = Join-Path $ProjectRoot "venv"
$VenvActivate   = Join-Path $VenvPath "Scripts\Activate.ps1"
$Requirements   = Join-Path $ProjectRoot "requirements.txt"
$EnvFile        = Join-Path $ProjectRoot "configs\.env"
$EnvExample     = Join-Path $ProjectRoot "configs\.env.example"
$SrcPath        = Join-Path $ProjectRoot "src"
$MigrateScript  = Join-Path $ProjectRoot "scripts\db\init_database.py"

$Host_ = "0.0.0.0"
$Port_ = 8000

# ── 辅助函数 ──────────────────────────────────────────────────────────
function Write-Step($msg) {
    Write-Host ""
    Write-Host ("=" * 60) -ForegroundColor DarkGray
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host ("=" * 60) -ForegroundColor DarkGray
}

function Write-Ok($msg)   { Write-Host "  [OK]  $msg" -ForegroundColor Green }
function Write-Warn($msg)  { Write-Host "  [!!]  $msg" -ForegroundColor Yellow }
function Write-Fail($msg)  { Write-Host "  [XX]  $msg" -ForegroundColor Red }
function Write-Info($msg)  { Write-Host "        $msg" -ForegroundColor Gray }

function Test-TcpPort($hostname, $port) {
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.Connect($hostname, $port)
        $tcp.Close()
        return $true
    } catch {
        return $false
    }
}

function Wait-ForPort($hostname, $port, $maxRetries = 20) {
    for ($i = 1; $i -le $maxRetries; $i++) {
        if (Test-TcpPort $hostname $port) { return $true }
        Write-Info "等待端口 ${hostname}:${port} ... ($i/$maxRetries)"
        Start-Sleep -Seconds 2
    }
    return $false
}

# ── 欢迎横幅 ──────────────────────────────────────────────────────────
Clear-Host
Write-Host ""
Write-Host "  _  _  __  __  ___  ___   ___  _  _  ___  ___ " -ForegroundColor Magenta
Write-Host " | || | \ \/ / |_ _|/ __| / __|| || |/ __||_ _|" -ForegroundColor Magenta
Write-Host " | __ |  >  <   | || (__  \__ \| __ |\__ \ | | " -ForegroundColor Magenta
Write-Host " |_||_| /_/\_\ |___|\___| |___/|_||_||___/|___|" -ForegroundColor Magenta
Write-Host ""
Write-Host "  Memory Service v0.0.4  -  Backend Launcher" -ForegroundColor DarkCyan
Write-Host ""

# ── Step 1: Python 检测 ───────────────────────────────────────────────
Write-Step "Step 1/7  检测 Python 环境"

$pythonCmd = $null
foreach ($cmd in @("python", "python3", "py")) {
    try {
        $ver = & $cmd --version 2>&1
        if ($ver -match "3\.(\d+)") {
            $pythonCmd = $cmd
            Write-Ok "找到 Python: $ver (命令: $cmd)"
            break
        }
    } catch { }
}

if (-not $pythonCmd) {
    Write-Fail "未找到 Python 3，请先安装 Python 3.10+"
    Write-Info "下载地址: https://www.python.org/downloads/"
    Read-Host "按回车键退出"
    exit 1
}

# ── Step 2: 虚拟环境 ─────────────────────────────────────────────────
Write-Step "Step 2/7  准备虚拟环境"

if (-not (Test-Path $VenvActivate)) {
    Write-Info "创建虚拟环境: $VenvPath"
    & $pythonCmd -m venv $VenvPath
    if (-not (Test-Path $VenvActivate)) {
        Write-Fail "创建虚拟环境失败"
        Read-Host "按回车键退出"
        exit 1
    }
    Write-Ok "虚拟环境已创建"
} else {
    Write-Ok "虚拟环境已存在"
}

Write-Info "激活虚拟环境..."
& $VenvActivate

# ── Step 3: 依赖安装 ─────────────────────────────────────────────────
Write-Step "Step 3/7  安装 Python 依赖"

if (Test-Path $Requirements) {
    Write-Info "pip install -r requirements.txt (仅更新缺失包)..."
    & python -m pip install -q --upgrade pip
    & pip install -q -r $Requirements
    Write-Ok "依赖安装完成"
} else {
    Write-Warn "未找到 requirements.txt，跳过依赖安装"
}

# ── Step 4: 环境配置 ─────────────────────────────────────────────────
Write-Step "Step 4/7  检查环境配置"

if (-not (Test-Path $EnvFile)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvFile
        Write-Ok "已从 .env.example 创建 configs\.env"
        Write-Warn "请根据实际情况修改 configs\.env 中的配置"
    } else {
        Write-Warn "未找到 configs\.env.example，跳过配置初始化"
    }
} else {
    Write-Ok "configs\.env 已存在"
}

# ── Step 5: 依赖服务检测 ─────────────────────────────────────────────
Write-Step "Step 5/7  检测基础设施服务"

$infraServices = [ordered]@{
    "Redis"      = @("localhost", 6379)
    "PostgreSQL" = @("localhost", 5432)
    "Qdrant"     = @("localhost", 6333)
    "Neo4j"      = @("localhost", 7687)
}

$missingServices = @()
foreach ($svc in $infraServices.Keys) {
    $addr = $infraServices[$svc][0]
    $port = $infraServices[$svc][1]
    if (Test-TcpPort $addr $port) {
        Write-Ok "$svc ($addr`:$port) 已就绪"
    } else {
        Write-Warn "$svc ($addr`:$port) 未检测到"
        $missingServices += $svc
    }
}

# 尝试用 Docker Compose 启动缺失的服务
if ($missingServices.Count -gt 0) {
    Write-Info "尝试通过 Docker Compose 启动缺失服务..."

    $dockerAvailable = $false
    try {
        $null = docker --version 2>&1
        $dockerAvailable = $true
    } catch { }

    if ($dockerAvailable) {
        $composeFile = Join-Path $ProjectRoot "docker-compose.yml"
        if (Test-Path $composeFile) {
            Write-Info "执行 docker-compose up -d..."
            Set-Location $ProjectRoot
            & docker-compose up -d 2>&1 | ForEach-Object { Write-Info $_ }

            Write-Info "等待 Docker 服务启动..."
            foreach ($svc in $missingServices) {
                $addr = $infraServices[$svc][0]
                $port = $infraServices[$svc][1]
                Write-Info "等待 $svc ($addr`:$port) ..."
                $ready = Wait-ForPort $addr $port 30
                if ($ready) {
                    Write-Ok "$svc 已通过 Docker 启动"
                } else {
                    Write-Warn "$svc 在 Docker 启动后仍无法连接"
                }
            }
        } else {
            Write-Warn "未找到 docker-compose.yml"
        }
    } else {
        Write-Warn "Docker 不可用，请手动启动以下服务: $($missingServices -join ', ')"
        Write-Info "  Redis:      docker run -d -p 6379:6379 redis:7-alpine"
        Write-Info "  PostgreSQL: docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:16-alpine"
        Write-Info "  Qdrant:     docker run -d -p 6333:6333 qdrant/qdrant:latest"
        Write-Info "  Neo4j:      docker run -d -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:5"
    }
}

# ── Step 6: 数据库迁移 ───────────────────────────────────────────────
Write-Step "Step 6/7  数据库迁移"

if (Test-TcpPort "localhost" 5432) {
    $env:PYTHONPATH = $SrcPath
    if (Test-Path $MigrateScript) {
        Write-Info "运行 init_database.py ..."
        & python $MigrateScript 2>&1 | ForEach-Object { Write-Info $_ }
        Write-Ok "数据库迁移完成"
    } else {
        Write-Warn "未找到迁移脚本 scripts\db\init_database.py，跳过"
    }
} else {
    Write-Warn "PostgreSQL 未就绪，跳过数据库迁移"
}

# ── Step 7: 启动服务 ─────────────────────────────────────────────────
Write-Step "Step 7/7  启动后端服务"

$env:PYTHONPATH = $SrcPath
Set-Location $ProjectRoot

Write-Host ""
Write-Host "  --------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  Multi-Agent Memory Service v0.0.4" -ForegroundColor White
Write-Host "  --------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  API:   http://${Host_}:${Port_}" -ForegroundColor Green
Write-Host "  Docs:  http://${Host_}:${Port_}/docs" -ForegroundColor Green
Write-Host "  Health: http://${Host_}:${Port_}/health" -ForegroundColor Green
Write-Host "  --------------------------------------------------" -ForegroundColor DarkGray
Write-Host "  按 Ctrl+C 停止服务" -ForegroundColor DarkGray
Write-Host ""

& python -m uvicorn memory_service.main:app --host $Host_ --port $Port_ --log-level info
