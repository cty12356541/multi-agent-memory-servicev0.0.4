$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

Write-Host "Running Database Migrations..." -ForegroundColor Green

$env:PGPASSWORD = "postgres"

Write-Host "`n1. Creating mid_term_logs table..." -ForegroundColor Cyan
docker exec -i memory_postgres psql -U postgres -d memory_service < migrations\postgres\001_mid_term_logs.sql
if ($LASTEXITCODE -eq 0) {
    Write-Host "   mid_term_logs table created" -ForegroundColor Green
} else {
    Write-Host "   Failed to create mid_term_logs table" -ForegroundColor Red
}

Write-Host "`n2. Creating relational_facts table..." -ForegroundColor Cyan
docker exec -i memory_postgres psql -U postgres -d memory_service < migrations\postgres\002_relational_facts.sql
if ($LASTEXITCODE -eq 0) {
    Write-Host "   relational_facts table created" -ForegroundColor Green
} else {
    Write-Host "   Failed to create relational_facts table" -ForegroundColor Red
}

Write-Host "`n3. Creating audit tables..." -ForegroundColor Cyan
docker exec -i memory_postgres psql -U postgres -d memory_service < migrations\postgres\003_audit_tables.sql
if ($LASTEXITCODE -eq 0) {
    Write-Host "   audit tables created" -ForegroundColor Green
} else {
    Write-Host "   Failed to create audit tables" -ForegroundColor Red
}

Write-Host "`nVerifying tables:" -ForegroundColor Cyan
docker exec memory_postgres psql -U postgres -d memory_service -c "\dt"

Write-Host "`nMigrations completed!" -ForegroundColor Green
