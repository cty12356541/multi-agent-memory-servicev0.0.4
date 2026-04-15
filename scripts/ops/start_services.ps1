Write-Host "Starting Memory Service Dependencies..." -ForegroundColor Green

Write-Host "`n1. Starting PostgreSQL..." -ForegroundColor Cyan
docker start memory_postgres
if ($LASTEXITCODE -eq 0) {
    Write-Host "   PostgreSQL started" -ForegroundColor Green
} else {
    Write-Host "   Starting PostgreSQL container..." -ForegroundColor Yellow
    docker run -d --name memory_postgres -p 5432:5432 `
        -e POSTGRES_DB=memory_service `
        -e POSTGRES_USER=postgres `
        -e POSTGRES_PASSWORD=postgres `
        postgres:16-alpine
}

Write-Host "`n2. Starting Redis..." -ForegroundColor Cyan
docker start memory_redis
if ($LASTEXITCODE -eq 0) {
    Write-Host "   Redis started" -ForegroundColor Green
} else {
    Write-Host "   Starting Redis container..." -ForegroundColor Yellow
    docker run -d --name memory_redis -p 6379:6379 redis:7-alpine
}

Write-Host "`n3. Starting Qdrant..." -ForegroundColor Cyan
docker start memory_qdrant
if ($LASTEXITCODE -eq 0) {
    Write-Host "   Qdrant started" -ForegroundColor Green
} else {
    Write-Host "   Starting Qdrant container..." -ForegroundColor Yellow
    docker run -d --name memory_qdrant -p 6333:6333 -p 6334:6334 qdrant/qdrant:v1.12.0
}

Write-Host "`n4. Starting Neo4j (optional)..." -ForegroundColor Cyan
docker start memory_neo4j 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host "   Neo4j started" -ForegroundColor Green
} else {
    Write-Host "   Neo4j not running (optional for MVP)" -ForegroundColor Yellow
}

Write-Host "`nWaiting for services to be ready..." -ForegroundColor Yellow
Start-Sleep -Seconds 5

Write-Host "`nChecking service health:" -ForegroundColor Cyan
Write-Host "PostgreSQL: " -NoNewline
try { docker exec memory_postgres pg_isready -U postgres } catch { Write-Host "Not ready" -ForegroundColor Red }

Write-Host "Redis: " -NoNewline
try { docker exec memory_redis redis-cli ping } catch { Write-Host "Not ready" -ForegroundColor Red }

Write-Host "Qdrant: " -NoNewline
try { $response = Invoke-WebRequest -Uri "http://localhost:6333/health" -UseBasicParsing; Write-Host "OK" -ForegroundColor Green } catch { Write-Host "Not ready" -ForegroundColor Red }

Write-Host "`nDependencies started!" -ForegroundColor Green
Write-Host "`nNext steps:" -ForegroundColor Cyan
Write-Host "1. Run database migrations: .\scripts\ops\migrate.ps1" -ForegroundColor White
Write-Host "2. Start the API: .\scripts\ops\start_api.ps1  (or: python -m memory_service.main)" -ForegroundColor White
Write-Host "3. Test the API: http://localhost:8000/docs" -ForegroundColor White
