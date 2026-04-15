# Memory Service Startup Script
# 设置 PYTHONPATH 后启动服务

$ErrorActionPreference = "Stop"

$ProjectRoot = "D:\公司项目\multi-agent-memory-servicev0.0.3"

Write-Host "=" * 50
Write-Host "Memory Service v0.0.3"
Write-Host "=" * 50

# 检查依赖服务
Write-Host "`nChecking dependencies..."
$services = @{
    "Redis" = "localhost:6379"
    "PostgreSQL" = "localhost:5432"
    "Qdrant" = "localhost:6333"
    "Neo4j" = "localhost:7474"
}

$allHealthy = $true
foreach ($svc in $services.Keys) {
    $addr = $services[$svc]
    try {
        $tcp = New-Object System.Net.Sockets.TcpClient
        $tcp.Connect($addr.Split(':')[0], [int]$addr.Split(':')[1])
        $tcp.Close()
        Write-Host "  [$svc] OK" -ForegroundColor Green
    } catch {
        Write-Host "  [$svc] NOT FOUND" -ForegroundColor Yellow
        $allHealthy = $false
    }
}

if (-not $allHealthy) {
    Write-Host "`nSome services not running."
    Write-Host "Start with: docker-compose up -d"
}

# 设置环境变量（关键！）
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
Write-Host "`nPYTHONPATH = $env:PYTHONPATH"

# 切换目录
Set-Location $ProjectRoot

# 直接使用 python 执行
Write-Host "`nStarting service..."
Write-Host "URL: http://127.0.0.1:8000"
Write-Host "Docs: http://127.0.0.1:8000/docs"
Write-Host "`nPress Ctrl+C to stop`n"

# 使用 & 调用操作符，设置 PYTHONPATH
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
python -m uvicorn memory_service.main:app --host 127.0.0.1 --port 8000 --reload