# 极速通道启动脚本

Write-Host "极速通道启动脚本"

# 检查 Python 版本
$pythonVersion = $PSVersionTable.PSVersion.Major
Write-Host "✅ Python 版本: $pythonVersion.$($PSVersionTable.PSVersion.Minor)"

# 创建虚拟环境
if (-not (Test-Path "venv")) {
    Write-Host "📦 创建虚拟环境..."
    python -m venv venv
}

# 激活虚拟环境
Write-Host "🔄 激活虚拟环境..."
& .\venv\Scripts\Activate.ps1

# 安装依赖
Write-Host "📥 安装依赖..."
pip install -r requirements.txt

# 复制配置文件
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "✅ 已创建 .env 配置文件"
}

# 启动依赖服务
Write-Host "🐳 启动 Docker 服务..."
docker-compose up -d

# 等待服务启动
Write-Host "⏳ 等待服务启动（10 秒）..."
Start-Sleep -Seconds 10

# 检查服务状态
Write-Host "🔍 检查服务状态..."
$services = @("postgres", "redis", "qdrant", "neo4j")
foreach ($service in $services) {
    $status = docker-compose ps --services $service --format "{{.Status}}"
    Write-Host "  - $service : $status"
}

# 运行数据库迁移
Write-Host "🗄️ 运行数据库迁移..."
powershell -NoProfile -File "scripts\ops\migrate.ps1"

# 启动应用
Write-Host ""
Write-Host "🚀 启动 Multi-Agent Memory Service v0.0.3"
Write-Host ""
Write-Host "极速通道特性："
Write-Host "  ✅ 简单问题 ≤ 100ms 响应"
Write-Host "  ✅ 关键词匹配 + 向量检索 + 轻量重排"
Write-Host "  ✅ 智能路由（自动选择最优通道）"
Write-Host "  ✅ 并发控制（LLM/数据库限制）"
Write-Host ""
Write-Host "启动命令："
Write-Host "  python -m uvicorn memory_service.main:app --reload"
Write-Host ""
Write-Host "或者使用："
Write-Host "  python -m memory_service"
Write-Host ""

# 启动服务
python -m uvicorn memory_service.main:app --reload --host 0.0.0.0 --port 8000
