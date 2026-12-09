# Test script for Complementary Data Provider API

$baseUrl = "http://localhost:8011"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "Testing Complementary Data Provider API" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

# Test 1: Health Check
Write-Host "Test 1: Health Check" -ForegroundColor Yellow
Write-Host "GET $baseUrl/health" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 2: Get all tactics (internal API)
Write-Host "Test 2: Get All Tactics (Internal API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/internal-api/model/tactics" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/internal-api/model/tactics" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 3: Get specific tactics with filters (internal API)
Write-Host "Test 3: Get Specific Tactics with Filters (Internal API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/internal-api/model/tactics?t=tactic1&t=tactic2&plantUml=false&examples=false" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/internal-api/model/tactics?t=tactic1&t=tactic2&plantUml=false&examples=false" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 4: Get single tactic (public API)
Write-Host "Test 4: Get Single Tactic (Public API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/tactic1" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/tactic1" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 5: Get tactic examples
Write-Host "Test 5: Get Tactic Examples" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/tactic1/examples" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/tactic1/examples" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 6: Get tactic definition
Write-Host "Test 6: Get Tactic Definition" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/tactic1/definition" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/tactic1/definition" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 7: Get all quality attributes (internal API)
Write-Host "Test 7: Get All Quality Attributes (Internal API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/internal-api/model/quality-attributes" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/internal-api/model/quality-attributes" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 8: Get specific quality attributes (internal API)
Write-Host "Test 8: Get Specific Quality Attributes (Internal API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/internal-api/model/quality-attributes?qa=qa1&qa=qa2" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/internal-api/model/quality-attributes?qa=qa1&qa=qa2" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 9: Get single quality attribute (public API)
Write-Host "Test 9: Get Single Quality Attribute (Public API)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/quality-attributes/qa1" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/quality-attributes/qa1" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

# Test 10: Get quality attribute definition
Write-Host "Test 10: Get Quality Attribute Definition" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/quality-attributes/qa1/definition" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/quality-attributes/qa1/definition" -Method Get
    Write-Host "Status: OK" -ForegroundColor Green
    $response | ConvertTo-Json -Depth 10
} catch {
    Write-Host "Status: Failed" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
}
Write-Host ""

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "All tests completed!" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
