# Test Script for Semantic Model Provider API
# Tests all endpoints of the service

$baseUrl = "http://localhost:8009"

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "Semantic Model Provider API Tests" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan

# Test 1: Health Check
Write-Host "Test 1: Health Check" -ForegroundColor Yellow
Write-Host "GET $baseUrl/health" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get
    Write-Host "✓ Status: $($response.status)" -ForegroundColor Green
    Write-Host "✓ Fuseki: $($response.fuseki)" -ForegroundColor Green
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 2: Full Model (TTL)
Write-Host "`nTest 2: Full Model (TTL format)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model" -ForegroundColor Gray
try {
    $response = Invoke-WebRequest -Uri "$baseUrl/api/model" -Method Get
    $contentType = $response.Headers.'Content-Type'[0]
    $contentLength = $response.Content.Length
    Write-Host "✓ Content-Type: $contentType" -ForegroundColor Green
    Write-Host "✓ Size: $contentLength bytes" -ForegroundColor Green
    Write-Host "✓ First 200 chars:" -ForegroundColor Green
    Write-Host $response.Content.Substring(0, [Math]::Min(200, $contentLength)) -ForegroundColor Gray
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 3: Quality Attributes
Write-Host "`nTest 3: Quality Attributes" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/quality-attributes" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/quality-attributes" -Method Get
    Write-Host "✓ Found $($response.Count) Quality Attributes" -ForegroundColor Green
    Write-Host "✓ First 10:" -ForegroundColor Green
    $response | Select-Object -First 10 | ForEach-Object { Write-Host "  - $($_.id)" -ForegroundColor Gray }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 4: All Tactics
Write-Host "`nTest 4: All Tactics" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics" -Method Get
    Write-Host "✓ Found $($response.Count) Tactics" -ForegroundColor Green
    Write-Host "✓ First 10:" -ForegroundColor Green
    $response | Select-Object -First 10 | ForEach-Object { 
        Write-Host "  - $($_.id) ($($_.type))" -ForegroundColor Gray 
    }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 5: Design Tactics
Write-Host "`nTest 5: Design Tactics" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/design-tactics" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/design-tactics" -Method Get
    Write-Host "✓ Found $($response.Count) Design Tactics" -ForegroundColor Green
    Write-Host "✓ First 5:" -ForegroundColor Green
    $response | Select-Object -First 5 | ForEach-Object { 
        Write-Host "  - $($_.id)" -ForegroundColor Gray 
    }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 6: Implementation Tactics
Write-Host "`nTest 6: Implementation Tactics" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/implementation-tactics" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/implementation-tactics" -Method Get
    Write-Host "✓ Found $($response.Count) Implementation Tactics" -ForegroundColor Green
    Write-Host "✓ First 5:" -ForegroundColor Green
    $response | Select-Object -First 5 | ForEach-Object { 
        Write-Host "  - $($_.id)" -ForegroundColor Gray 
    }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
}

# Test 7: Relevant Tactics (without relations)
Write-Host "`nTest 7: Relevant Tactics (Security + Performance, no relations)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/relevant?qa=Security&qa=Performance_Efficiency" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/relevant?qa=Security&qa=Performance_Efficiency" -Method Get
    Write-Host "✓ Found $($response.Tactics.Count) Relevant Tactics" -ForegroundColor Green
    if ($response.Tactics.Count -gt 0) {
        Write-Host "✓ First 5 tactics:" -ForegroundColor Green
        $response.Tactics | Select-Object -First 5 | ForEach-Object { 
            Write-Host "  - $($_.Tactic) ($($_.Type))" -ForegroundColor Gray 
        }
    }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "  Response: $($_.ErrorDetails.Message)" -ForegroundColor Red
}

# Test 8: Relevant Tactics (with relations)
Write-Host "`nTest 8: Relevant Tactics (Security, with tactic relations)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/relevant?qa=Security&includeTacticRelations=true" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/relevant?qa=Security&includeTacticRelations=true" -Method Get
    Write-Host "✓ Found $($response.Tactics.Count) Relevant Tactics" -ForegroundColor Green
    if ($response.Tactics.Count -gt 0) {
        Write-Host "✓ First tactic with relations:" -ForegroundColor Green
        $firstTactic = $response.Tactics[0]
        Write-Host "  Tactic: $($firstTactic.Tactic) ($($firstTactic.Type))" -ForegroundColor Gray
        if ($firstTactic.Affects -and $firstTactic.Affects.Count -gt 0) {
            Write-Host "  Affects: $($firstTactic.Affects.Count) tactics" -ForegroundColor Gray
            $firstTactic.Affects | Select-Object -First 3 | ForEach-Object {
                Write-Host "    → $($_.Tactic) (Score: $($_.Score))" -ForegroundColor DarkGray
            }
        } else {
            Write-Host "  Affects: none" -ForegroundColor Gray
        }
        if ($firstTactic.AffectedBy -and $firstTactic.AffectedBy.Count -gt 0) {
            Write-Host "  AffectedBy: $($firstTactic.AffectedBy.Count) tactics" -ForegroundColor Gray
            $firstTactic.AffectedBy | Select-Object -First 3 | ForEach-Object {
                Write-Host "    ← $($_.Tactic) (Score: $($_.Score))" -ForegroundColor DarkGray
            }
        } else {
            Write-Host "  AffectedBy: none" -ForegroundColor Gray
        }
    }
} catch {
    Write-Host "✗ Error: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "  Response: $($_.ErrorDetails.Message)" -ForegroundColor Red
}

# Test 9: Error Case - No QAs provided
Write-Host "`nTest 9: Error Case - No QAs provided (should fail with 400)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/relevant" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/relevant" -Method Get
    Write-Host "✗ Expected error but got success" -ForegroundColor Red
} catch {
    if ($_.Exception.Response.StatusCode -eq 422) {
        Write-Host "✓ Correctly returned 422 Unprocessable Entity" -ForegroundColor Green
    } else {
        Write-Host "? Got status code: $($_.Exception.Response.StatusCode)" -ForegroundColor Yellow
    }
}

# Test 10: Error Case - Invalid QA
Write-Host "`nTest 10: Error Case - Invalid QA (should return 404)" -ForegroundColor Yellow
Write-Host "GET $baseUrl/api/model/tactics/relevant?qa=InvalidQA123" -ForegroundColor Gray
try {
    $response = Invoke-RestMethod -Uri "$baseUrl/api/model/tactics/relevant?qa=InvalidQA123" -Method Get
    Write-Host "✗ Expected error but got success with $($response.Tactics.Count) tactics" -ForegroundColor Red
} catch {
    if ($_.Exception.Response.StatusCode -eq 404) {
        Write-Host "✓ Correctly returned 404 Not Found" -ForegroundColor Green
    } else {
        Write-Host "? Got status code: $($_.Exception.Response.StatusCode)" -ForegroundColor Yellow
    }
}

Write-Host "`n========================================" -ForegroundColor Cyan
Write-Host "All tests completed!" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan
