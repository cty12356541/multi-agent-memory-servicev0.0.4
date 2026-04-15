# E2E Test Runner Script
$ErrorActionPreference = "Stop"

Write-Host "=" * 60
Write-Host "Memory Service E2E Test"
Write-Host "=" * 60

# Set Python path
$env:PYTHONPATH = "src"

# Check if services are running
Write-Host "`nChecking services..."
try {
    $health = Invoke-RestMethod -Uri "http://localhost:8000/health" -Method Get -TimeoutSec 5
    Write-Host "[OK] Service is running" -ForegroundColor Green
} catch {
    Write-Host "[WARN] Service not responding" -ForegroundColor Yellow
    Write-Host "Please start services first:"
    Write-Host "  docker-compose up -d"
    Write-Host "  python -m uvicorn memory_service.main:app --reload"
    exit 1
}

# Run test
Write-Host "`nRunning E2E tests..."
Set-Location "D:\公司项目\multi-agent-memory-servicev0.0.3"
python tests\e2e\test_run.py