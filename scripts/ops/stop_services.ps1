Write-Host "Stopping Memory Service Dependencies..." -ForegroundColor Yellow

Write-Host "`nStopping containers..." -ForegroundColor Cyan
docker stop memory_postgres memory_redis memory_qdrant memory_neo4j 2>$null
Write-Host "Containers stopped" -ForegroundColor Green

Write-Host "`nTo remove containers, run: docker rm memory_postgres memory_redis memory_qdrant memory_neo4j" -ForegroundColor Yellow
