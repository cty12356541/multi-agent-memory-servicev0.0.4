Write-Host "Testing Memory Service API..." -ForegroundColor Green

$baseUrl = "http://localhost:8000/api/v1"

Write-Host "`n1. Health Check..." -ForegroundColor Cyan
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    Write-Host "   Status: $($response.status)" -ForegroundColor Green
} catch {
    Write-Host "   Failed: $_" -ForegroundColor Red
    exit 1
}

Write-Host "`n2. Simple Memory Query..." -ForegroundColor Cyan
$body = @{
    agent_name = "test_agent"
    token_key = "tk_rw"
    request = "What information is available?"
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$baseUrl/memory" -Method Post -Body $body -ContentType "application/json"
    Write-Host "   Request ID: $($response.request_id)" -ForegroundColor Green
    Write-Host "   Answer: $($response.answer)" -ForegroundColor White
    Write-Host "   Memory blocks: $($response.memory_blocks.Count)" -ForegroundColor Cyan
} catch {
    Write-Host "   Failed: $_" -ForegroundColor Red
}

Write-Host "`n3. Extended Request with Dry Run..." -ForegroundColor Cyan
$body = @{
    agent_name = "test_agent"
    token_key = "tk_rw"
    request = "Remember: Project Alpha requires design approval before implementation"
    team_id = "alpha-team"
    session_id = "test-session"
    dry_run = $true
} | ConvertTo-Json

try {
    $response = Invoke-RestMethod -Uri "$baseUrl/memory/extended" -Method Post -Body $body -ContentType "application/json"
    Write-Host "   Request ID: $($response.request_id)" -ForegroundColor Green
    Write-Host "   Write actions: $($response.writes.Count)" -ForegroundColor Cyan
} catch {
    Write-Host "   Failed: $_" -ForegroundColor Red
}

Write-Host "`nAPI Tests completed!" -ForegroundColor Green
Write-Host "For interactive testing, visit: http://localhost:8000/docs" -ForegroundColor Yellow
