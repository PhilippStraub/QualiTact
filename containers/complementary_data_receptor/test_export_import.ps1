# Test script for Export/Import endpoints
# Tests GET /api/model/complementary-data (complementary_data_provider)
# and POST /api/model/complementary-data (complementary_data_receptor)

$providerUrl = "http://localhost:8001"  # complementary_data_provider
$receptorUrl = "http://localhost:8000"  # complementary_data_receptor
$exportFile = "complementary_data_export.json"

Write-Host "===================================" -ForegroundColor Cyan
Write-Host "Testing Export/Import Endpoints" -ForegroundColor Cyan
Write-Host "===================================" -ForegroundColor Cyan
Write-Host ""

# Test 1: Health Check Provider
Write-Host "Test 1: Health Check (Provider)" -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$providerUrl/health" -Method GET -UseBasicParsing
    Write-Host "✓ Provider health check successful" -ForegroundColor Green
    Write-Host "Status: $($response.StatusCode)" -ForegroundColor Gray
} catch {
    Write-Host "✗ Provider health check failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Make sure complementary_data_provider is running on port 8001" -ForegroundColor Yellow
    exit 1
}
Write-Host ""

# Test 2: Health Check Receptor
Write-Host "Test 2: Health Check (Receptor)" -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$receptorUrl/health" -Method GET -UseBasicParsing
    Write-Host "✓ Receptor health check successful" -ForegroundColor Green
    Write-Host "Status: $($response.StatusCode)" -ForegroundColor Gray
} catch {
    Write-Host "✗ Receptor health check failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Make sure complementary_data_receptor is running on port 8000" -ForegroundColor Yellow
    exit 1
}
Write-Host ""

# Test 3: Export Complementary Data
Write-Host "Test 3: Export Complementary Data (GET from Provider)" -ForegroundColor Yellow
try {
    $response = Invoke-WebRequest -Uri "$providerUrl/api/model/complementary-data" -Method GET -UseBasicParsing
    $exportData = $response.Content | ConvertFrom-Json
    
    Write-Host "✓ Export successful" -ForegroundColor Green
    Write-Host "Status: $($response.StatusCode)" -ForegroundColor Gray
    Write-Host "Version: $($exportData.response.metadata.version)" -ForegroundColor Gray
    Write-Host "Timestamp: $($exportData.response.metadata.timestamp)" -ForegroundColor Gray
    Write-Host "Statistics:" -ForegroundColor Gray
    Write-Host "  - Tactics: $($exportData.response.metadata.statistics.total_tactics)" -ForegroundColor Gray
    Write-Host "  - Quality Attributes: $($exportData.response.metadata.statistics.total_quality_attributes)" -ForegroundColor Gray
    Write-Host "  - Examples: $($exportData.response.metadata.statistics.total_examples)" -ForegroundColor Gray
    
    # Save to file
    $exportData | ConvertTo-Json -Depth 10 | Out-File -FilePath $exportFile -Encoding UTF8
    Write-Host "✓ Export saved to: $exportFile" -ForegroundColor Green
    
} catch {
    Write-Host "✗ Export failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
Write-Host ""

# Test 4: Display sample tactic (if available)
if ($exportData.response.tactics.Count -gt 0) {
    Write-Host "Test 4: Sample Tactic Data" -ForegroundColor Yellow
    $sampleTactic = $exportData.response.tactics[0]
    Write-Host "ID: $($sampleTactic.id)" -ForegroundColor Gray
    Write-Host "Name: $($sampleTactic.name)" -ForegroundColor Gray
    Write-Host "Definition: $($sampleTactic.definition.Substring(0, [Math]::Min(100, $sampleTactic.definition.Length)))..." -ForegroundColor Gray
    Write-Host "Examples: $($sampleTactic.examples.Count)" -ForegroundColor Gray
    Write-Host ""
}

# Test 5: Display sample quality attribute (if available)
if ($exportData.response.'quality-attributes'.Count -gt 0) {
    Write-Host "Test 5: Sample Quality Attribute Data" -ForegroundColor Yellow
    $sampleQA = $exportData.response.'quality-attributes'[0]
    Write-Host "ID: $($sampleQA.id)" -ForegroundColor Gray
    Write-Host "Name: $($sampleQA.name)" -ForegroundColor Gray
    Write-Host "Definition: $($sampleQA.definition)" -ForegroundColor Gray
    Write-Host ""
}

# Test 6: Import Complementary Data (POST to Receptor)
Write-Host "Test 6: Import Complementary Data (POST to Receptor)" -ForegroundColor Yellow
try {
    $importJson = Get-Content $exportFile -Raw
    $response = Invoke-WebRequest -Uri "$receptorUrl/api/model/complementary-data" `
        -Method POST `
        -ContentType "application/json" `
        -Body $importJson `
        -UseBasicParsing
    
    $importResult = $response.Content | ConvertFrom-Json
    
    Write-Host "✓ Import successful" -ForegroundColor Green
    Write-Host "Status: $($response.StatusCode)" -ForegroundColor Gray
    Write-Host "Message: $($importResult.message)" -ForegroundColor Gray
    Write-Host ""
    Write-Host "Tactics Statistics:" -ForegroundColor Gray
    Write-Host "  - In Import: $($importResult.statistics.tactics.in_import)" -ForegroundColor Gray
    Write-Host "  - Matched: $($importResult.statistics.tactics.matched)" -ForegroundColor Gray
    Write-Host "  - Unmatched in Import: $($importResult.statistics.tactics.unmatched_in_import.Count)" -ForegroundColor Gray
    Write-Host "  - Not in Import: $($importResult.statistics.tactics.not_in_import.Count)" -ForegroundColor Gray
    
    if ($importResult.statistics.tactics.unmatched_in_import.Count -gt 0) {
        Write-Host "  - Unmatched IDs: $($importResult.statistics.tactics.unmatched_in_import -join ', ')" -ForegroundColor Yellow
    }
    if ($importResult.statistics.tactics.not_in_import.Count -gt 0) {
        Write-Host "  - Not in Import: $($importResult.statistics.tactics.not_in_import -join ', ')" -ForegroundColor Yellow
    }
    
    Write-Host ""
    Write-Host "Quality Attributes Statistics:" -ForegroundColor Gray
    Write-Host "  - In Import: $($importResult.statistics.quality_attributes.in_import)" -ForegroundColor Gray
    Write-Host "  - Matched: $($importResult.statistics.quality_attributes.matched)" -ForegroundColor Gray
    Write-Host "  - Unmatched in Import: $($importResult.statistics.quality_attributes.unmatched_in_import.Count)" -ForegroundColor Gray
    Write-Host "  - Not in Import: $($importResult.statistics.quality_attributes.not_in_import.Count)" -ForegroundColor Gray
    
    if ($importResult.statistics.quality_attributes.unmatched_in_import.Count -gt 0) {
        Write-Host "  - Unmatched IDs: $($importResult.statistics.quality_attributes.unmatched_in_import -join ', ')" -ForegroundColor Yellow
    }
    if ($importResult.statistics.quality_attributes.not_in_import.Count -gt 0) {
        Write-Host "  - Not in Import: $($importResult.statistics.quality_attributes.not_in_import -join ', ')" -ForegroundColor Yellow
    }
    
    Write-Host ""
    Write-Host "Updated:" -ForegroundColor Gray
    Write-Host "  - Tactics: $($importResult.updated_tactics.Count)" -ForegroundColor Gray
    Write-Host "  - Quality Attributes: $($importResult.updated_quality_attributes.Count)" -ForegroundColor Gray
    
} catch {
    Write-Host "✗ Import failed: $($_.Exception.Message)" -ForegroundColor Red
    if ($_.Exception.Response) {
        $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
        $reader.BaseStream.Position = 0
        $reader.DiscardBufferedData()
        $responseBody = $reader.ReadToEnd()
        Write-Host "Response body: $responseBody" -ForegroundColor Red
    }
    exit 1
}
Write-Host ""

# Test 7: Verify Example IDs were regenerated
Write-Host "Test 7: Verify Example IDs were regenerated" -ForegroundColor Yellow
try {
    $response2 = Invoke-WebRequest -Uri "$providerUrl/api/model/complementary-data" -Method GET -UseBasicParsing
    $exportData2 = $response2.Content | ConvertFrom-Json
    
    # Compare first tactic's example IDs (if available)
    if ($exportData.response.tactics.Count -gt 0 -and $exportData.response.tactics[0].examples.Count -gt 0) {
        $originalExampleId = $exportData.response.tactics[0].examples[0].id
        $newExampleId = $exportData2.response.tactics[0].examples[0].id
        
        if ($originalExampleId -ne $newExampleId) {
            Write-Host "✓ Example IDs were regenerated (as expected)" -ForegroundColor Green
            Write-Host "  Original ID: $originalExampleId" -ForegroundColor Gray
            Write-Host "  New ID: $newExampleId" -ForegroundColor Gray
        } else {
            Write-Host "⚠ Example IDs were NOT regenerated (unexpected)" -ForegroundColor Yellow
            Write-Host "  ID: $originalExampleId" -ForegroundColor Gray
        }
    } else {
        Write-Host "⊘ No examples available to compare" -ForegroundColor Gray
    }
    
} catch {
    Write-Host "✗ Verification failed: $($_.Exception.Message)" -ForegroundColor Red
}
Write-Host ""

Write-Host "===================================" -ForegroundColor Cyan
Write-Host "All tests completed!" -ForegroundColor Cyan
Write-Host "===================================" -ForegroundColor Cyan
