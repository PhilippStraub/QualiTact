# Test Cache Invalidation
# Tests the automatic nginx cache purging after model updates

Write-Host "=== Nginx Cache Invalidation Test ===" -ForegroundColor Cyan
Write-Host ""

# Test 1: Verify nginx is running
Write-Host "Test 1: Checking nginx status..." -ForegroundColor Yellow
$nginxStatus = docker ps --filter "name=nginx" --format "{{.Status}}"
if ($nginxStatus -like "*Up*") {
    Write-Host "✓ Nginx is running: $nginxStatus" -ForegroundColor Green
} else {
    Write-Host "✗ Nginx is not running!" -ForegroundColor Red
    exit 1
}
Write-Host ""

# Test 2: Check cache manager service
Write-Host "Test 2: Checking Cache Manager service..." -ForegroundColor Yellow
try {
    $healthResponse = docker exec nginx curl -s http://127.0.0.1:8080/health
    $health = $healthResponse | ConvertFrom-Json
    if ($health.status -eq "healthy") {
        Write-Host "✓ Cache Manager is healthy" -ForegroundColor Green
    } else {
        Write-Host "✗ Cache Manager returned unexpected status: $healthResponse" -ForegroundColor Red
    }
} catch {
    Write-Host "✗ Cache Manager health check failed: $_" -ForegroundColor Red
}
Write-Host ""

# Test 3: Check cache purge endpoint (internal access)
Write-Host "Test 3: Testing cache purge endpoint (internal)..." -ForegroundColor Yellow
try {
    $purgeResponse = docker exec nginx curl -s -X POST http://127.0.0.1:8080/purge
    $purge = $purgeResponse | ConvertFrom-Json
    if ($purge.status -eq "success") {
        Write-Host "✓ Cache purge successful: $($purge.message)" -ForegroundColor Green
        Write-Host "  Output: $($purge.output)" -ForegroundColor Gray
    } else {
        Write-Host "✗ Cache purge failed: $purgeResponse" -ForegroundColor Red
    }
} catch {
    Write-Host "✗ Cache purge request failed: $_" -ForegroundColor Red
}
Write-Host ""

# Test 4: Check external access is blocked
Write-Host "Test 4: Verifying external access is blocked..." -ForegroundColor Yellow
try {
    $externalResponse = Invoke-WebRequest -Uri "http://localhost/api/admin/cache/purge" `
        -Method POST -ErrorAction Stop
    Write-Host "✗ External access should be blocked but got response: $($externalResponse.StatusCode)" -ForegroundColor Red
} catch {
    if ($_.Exception.Response.StatusCode -eq 403) {
        Write-Host "✓ External access correctly blocked (403 Forbidden)" -ForegroundColor Green
    } else {
        Write-Host "! Unexpected response: $($_.Exception.Message)" -ForegroundColor Yellow
    }
}
Write-Host ""

# Test 5: Check aggregator can reach nginx
Write-Host "Test 5: Testing aggregator → nginx connectivity..." -ForegroundColor Yellow
try {
    $aggTest = docker exec semantic-model-aggregator sh -c "command -v curl >/dev/null 2>&1 && curl -s -X POST http://nginx/api/admin/cache/purge || echo 'curl not available'"
    
    if ($aggTest -like "*Cache purge*" -or $aggTest -like "*success*") {
        Write-Host "✓ Aggregator can reach nginx cache purge endpoint" -ForegroundColor Green
        Write-Host "  Response: $aggTest" -ForegroundColor Gray
    } elseif ($aggTest -eq "curl not available") {
        Write-Host "! curl not available in aggregator (using httpx in Python instead)" -ForegroundColor Yellow
        Write-Host "  This is OK - httpx is used in production code" -ForegroundColor Gray
    } else {
        Write-Host "! Unexpected response: $aggTest" -ForegroundColor Yellow
    }
} catch {
    Write-Host "! Test inconclusive: $_" -ForegroundColor Yellow
}
Write-Host ""

# Test 6: Check cache directory
Write-Host "Test 6: Checking cache directory..." -ForegroundColor Yellow
$cacheFiles = docker exec nginx find /var/cache/nginx -type f | Measure-Object -Line
Write-Host "  Cache files count: $($cacheFiles.Lines)" -ForegroundColor Gray

if ($cacheFiles.Lines -eq 0) {
    Write-Host "✓ Cache is empty (recently purged or no cached content yet)" -ForegroundColor Green
} else {
    Write-Host "  Cache contains $($cacheFiles.Lines) files" -ForegroundColor Gray
}
Write-Host ""

# Test 7: Check processes in nginx container
Write-Host "Test 7: Checking running processes in nginx container..." -ForegroundColor Yellow
$processes = docker exec nginx ps aux
Write-Host "Processes:" -ForegroundColor Gray
$processes | Select-String -Pattern "(nginx|python|cache_manager)" | ForEach-Object {
    Write-Host "  $_" -ForegroundColor Gray
}

if ($processes -match "cache_manager.py") {
    Write-Host "✓ Cache manager process is running" -ForegroundColor Green
} else {
    Write-Host "✗ Cache manager process not found!" -ForegroundColor Red
}
Write-Host ""

# Summary
Write-Host "=== Test Summary ===" -ForegroundColor Cyan
Write-Host "All tests completed. Review results above." -ForegroundColor White
Write-Host ""
Write-Host "To test end-to-end cache invalidation:" -ForegroundColor Yellow
Write-Host "1. Send a model update via /api/admin/model/update" -ForegroundColor White
Write-Host "2. Check aggregator logs: docker logs semantic-model-aggregator | Select-String 'cache'" -ForegroundColor White
Write-Host "3. Verify cache was purged successfully" -ForegroundColor White
