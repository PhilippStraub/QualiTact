# QualiTact Nginx Reverse Proxy Test Script
# Tests all public and admin endpoints exposed through Nginx

$baseUrl = "http://localhost"
$testResults = @()

function Test-Endpoint {
    param(
        [string]$Name,
        [string]$Method,
        [string]$Url,
        [int]$ExpectedStatus = 200,
        [hashtable]$Headers = @{},
        [object]$Body = $null
    )
    
    Write-Host "`nTesting: $Name" -ForegroundColor Cyan
    Write-Host "  $Method $Url"
    
    try {
        $params = @{
            Uri = $Url
            Method = $Method
            Headers = $Headers
            TimeoutSec = 30
        }
        
        if ($Body) {
            $params.Body = $Body
            $params.ContentType = 'application/json'
        }
        
        $response = Invoke-WebRequest @params -UseBasicParsing
        
        if ($response.StatusCode -eq $ExpectedStatus) {
            Write-Host "  ✓ PASS - Status: $($response.StatusCode)" -ForegroundColor Green
            
            # Check for cache headers
            $cacheStatus = $response.Headers['X-Cache-Status']
            if ($cacheStatus) {
                Write-Host "  Cache Status: $cacheStatus" -ForegroundColor Yellow
            }
            
            $testResults += [PSCustomObject]@{
                Name = $Name
                Status = "PASS"
                StatusCode = $response.StatusCode
                CacheStatus = $cacheStatus
            }
            
            return $response
        } else {
            Write-Host "  ✗ FAIL - Expected: $ExpectedStatus, Got: $($response.StatusCode)" -ForegroundColor Red
            $testResults += [PSCustomObject]@{
                Name = $Name
                Status = "FAIL"
                StatusCode = $response.StatusCode
                CacheStatus = $null
            }
        }
    }
    catch {
        Write-Host "  ✗ ERROR - $($_.Exception.Message)" -ForegroundColor Red
        $testResults += [PSCustomObject]@{
            Name = $Name
            Status = "ERROR"
            StatusCode = $_.Exception.Response.StatusCode.Value__
            CacheStatus = $null
        }
    }
}

Write-Host "========================================" -ForegroundColor Magenta
Write-Host "QualiTact Nginx Endpoint Tests" -ForegroundColor Magenta
Write-Host "========================================" -ForegroundColor Magenta

# Test Public Endpoints
Write-Host "`n=== PUBLIC ENDPOINTS ===" -ForegroundColor Magenta

Test-Endpoint -Name "Health Check" -Method GET -Url "$baseUrl/api/health"

Test-Endpoint -Name "Get Full Semantic Model" -Method GET -Url "$baseUrl/api/model"

Test-Endpoint -Name "Get Quality Attributes" -Method GET -Url "$baseUrl/api/model/quality-attributes"

Test-Endpoint -Name "Get Quality Attributes (with minScore)" -Method GET -Url "$baseUrl/api/model/quality-attributes?minScore=0.1"

# Note: Replace 'modifiability' with an actual QA ID from your system
Test-Endpoint -Name "Get Single Quality Attribute" -Method GET -Url "$baseUrl/api/model/quality-attributes/modifiability"

Test-Endpoint -Name "Get Quality Attribute Definition" -Method GET -Url "$baseUrl/api/model/quality-attributes/modifiability/definition"

Test-Endpoint -Name "Get Tactics" -Method GET -Url "$baseUrl/api/model/tactics"

Test-Endpoint -Name "Get Tactics (with minScore)" -Method GET -Url "$baseUrl/api/model/tactics?minScore=0.3"

# Note: Replace 'encapsulate' with an actual tactic ID from your system
Test-Endpoint -Name "Get Single Tactic" -Method GET -Url "$baseUrl/api/model/tactics/encapsulate"

Test-Endpoint -Name "Get Tactic Definition" -Method GET -Url "$baseUrl/api/model/tactics/encapsulate/definition"

Test-Endpoint -Name "Get Tactic Examples" -Method GET -Url "$baseUrl/api/model/tactics/encapsulate/examples"

Test-Endpoint -Name "Get Design Tactics" -Method GET -Url "$baseUrl/api/model/tactics/design-tactics"

Test-Endpoint -Name "Get Implementation Tactics" -Method GET -Url "$baseUrl/api/model/tactics/implementation-tactics"

# Test Admin Endpoints
Write-Host "`n=== ADMIN ENDPOINTS ===" -ForegroundColor Magenta

Test-Endpoint -Name "Admin Health Check" -Method GET -Url "$baseUrl/api/admin/health"

Test-Endpoint -Name "Get Update Status" -Method GET -Url "$baseUrl/api/admin/model/update/status"

Test-Endpoint -Name "Get CSV Version" -Method GET -Url "$baseUrl/api/admin/model/csv/version"

Test-Endpoint -Name "Get Cache Statistics" -Method GET -Url "$baseUrl/api/admin/model/cache/stats"

# Test Cache Behavior (request same endpoint twice)
Write-Host "`n=== CACHE TESTING ===" -ForegroundColor Magenta

Write-Host "`nFirst request (should be MISS):"
$first = Test-Endpoint -Name "Cache Test - First Request" -Method GET -Url "$baseUrl/api/model/quality-attributes"

Write-Host "`nSecond request (should be HIT):"
$second = Test-Endpoint -Name "Cache Test - Second Request" -Method GET -Url "$baseUrl/api/model/quality-attributes"

# Test Rate Limiting (optional - will make 101 requests)
Write-Host "`n=== RATE LIMITING TEST (Optional) ===" -ForegroundColor Magenta
$testRateLimiting = $false # Set to $true to test rate limiting

if ($testRateLimiting) {
    Write-Host "Making 101 requests to test rate limiting (100/min limit)..."
    
    for ($i = 1; $i -le 101; $i++) {
        try {
            $response = Invoke-WebRequest -Uri "$baseUrl/api/health" -Method GET -UseBasicParsing -TimeoutSec 5
            if ($i % 10 -eq 0) {
                Write-Host "  Request $i`: $($response.StatusCode)" -ForegroundColor Gray
            }
        }
        catch {
            if ($_.Exception.Response.StatusCode.Value__ -eq 429) {
                Write-Host "  ✓ Rate limit triggered at request $i (429 Too Many Requests)" -ForegroundColor Green
                break
            }
            else {
                Write-Host "  Unexpected error at request $i`: $($_.Exception.Message)" -ForegroundColor Yellow
            }
        }
    }
}

# Test Frontend Access
Write-Host "`n=== FRONTEND ACCESS ===" -ForegroundColor Magenta

Test-Endpoint -Name "Frontend Index" -Method GET -Url "$baseUrl/"
Test-Endpoint -Name "Frontend Index.html" -Method GET -Url "$baseUrl/index.html"

# Test CORS (check for CORS headers)
Write-Host "`n=== CORS HEADERS CHECK ===" -ForegroundColor Magenta

try {
    $response = Invoke-WebRequest -Uri "$baseUrl/api/health" -Method GET -UseBasicParsing
    
    $corsOrigin = $response.Headers['Access-Control-Allow-Origin']
    $corsMethods = $response.Headers['Access-Control-Allow-Methods']
    
    if ($corsOrigin) {
        Write-Host "  ✓ Access-Control-Allow-Origin: $corsOrigin" -ForegroundColor Green
    } else {
        Write-Host "  ✗ Access-Control-Allow-Origin header missing" -ForegroundColor Red
    }
    
    if ($corsMethods) {
        Write-Host "  ✓ Access-Control-Allow-Methods: $corsMethods" -ForegroundColor Green
    } else {
        Write-Host "  ✗ Access-Control-Allow-Methods header missing" -ForegroundColor Red
    }
}
catch {
    Write-Host "  ✗ Failed to check CORS headers: $($_.Exception.Message)" -ForegroundColor Red
}

# Test that internal endpoints are NOT accessible
Write-Host "`n=== INTERNAL ENDPOINT BLOCKING ===" -ForegroundColor Magenta

Write-Host "`nTesting that internal endpoints are blocked..."
try {
    # Try to access the internal API endpoint (should fail or timeout)
    $response = Invoke-WebRequest -Uri "$baseUrl/internal-api/model/tactics" -Method GET -UseBasicParsing -TimeoutSec 5
    Write-Host "  ✗ FAIL - Internal endpoint is accessible! Status: $($response.StatusCode)" -ForegroundColor Red
}
catch {
    if ($_.Exception.Response.StatusCode.Value__ -eq 404) {
        Write-Host "  ✓ PASS - Internal endpoint correctly returns 404 (route not defined in Nginx)" -ForegroundColor Green
    }
    elseif ($_.Exception.Message -like "*timed out*") {
        Write-Host "  ✓ PASS - Internal endpoint correctly times out (not accessible)" -ForegroundColor Green
    }
    else {
        Write-Host "  ✓ PASS - Internal endpoint blocked: $($_.Exception.Message)" -ForegroundColor Green
    }
}

# Print Summary
Write-Host "`n========================================" -ForegroundColor Magenta
Write-Host "TEST SUMMARY" -ForegroundColor Magenta
Write-Host "========================================" -ForegroundColor Magenta

$passed = ($testResults | Where-Object { $_.Status -eq "PASS" }).Count
$failed = ($testResults | Where-Object { $_.Status -eq "FAIL" }).Count
$errors = ($testResults | Where-Object { $_.Status -eq "ERROR" }).Count
$total = $testResults.Count

Write-Host "`nTotal Tests: $total"
Write-Host "Passed: $passed" -ForegroundColor Green
Write-Host "Failed: $failed" -ForegroundColor $(if ($failed -gt 0) { "Red" } else { "Gray" })
Write-Host "Errors: $errors" -ForegroundColor $(if ($errors -gt 0) { "Red" } else { "Gray" })

if ($failed -eq 0 -and $errors -eq 0) {
    Write-Host "`n✓ All tests passed!" -ForegroundColor Green
} else {
    Write-Host "`n✗ Some tests failed or encountered errors." -ForegroundColor Red
}

Write-Host "`nDetailed Results:"
$testResults | Format-Table -AutoSize
