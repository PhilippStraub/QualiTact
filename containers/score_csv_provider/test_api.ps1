# Test Script for Score CSV Provider API
# This script tests the CSV Provider endpoints

$baseUrl = "http://localhost:8008"

Write-Host "=== Score CSV Provider API Tests ===" -ForegroundColor Cyan
Write-Host ""

# Test 1: Health Check
Write-Host "1. Testing Health Check..." -ForegroundColor Yellow
try {
    $healthResponse = Invoke-RestMethod -Uri "$baseUrl/health" -Method Get -ErrorAction Stop
    Write-Host "   Status: $($healthResponse.status)" -ForegroundColor Green
    Write-Host "   MongoDB: $($healthResponse.mongodb)" -ForegroundColor Green
} catch {
    Write-Host "   ERROR: $_" -ForegroundColor Red
}
Write-Host ""

# Test 2: Get Version
Write-Host "2. Testing GET /model/csv/version..." -ForegroundColor Yellow
try {
    $versionResponse = Invoke-RestMethod -Uri "$baseUrl/model/csv/version" -Method Get -ErrorAction Stop
    Write-Host "   Model: $($versionResponse.model)" -ForegroundColor Green
    Write-Host "   Update ID: $($versionResponse.update_id)" -ForegroundColor Green
} catch {
    Write-Host "   ERROR: $_" -ForegroundColor Red
    if ($_.Exception.Response.StatusCode.Value__ -eq 404) {
        Write-Host "   (No CSV files found in database - this is expected if no data has been processed yet)" -ForegroundColor Yellow
    }
}
Write-Host ""

# Test 3: Get CSV Files
Write-Host "3. Testing GET /model/csv..." -ForegroundColor Yellow
try {
    $csvResponse = Invoke-RestMethod -Uri "$baseUrl/model/csv" -Method Get -ErrorAction Stop
    Write-Host "   Model: $($csvResponse.model)" -ForegroundColor Green
    Write-Host "   Update ID: $($csvResponse.update_id)" -ForegroundColor Green
    Write-Host "   Number of files: $($csvResponse.files.Count)" -ForegroundColor Green
    Write-Host ""
    
    # Display file information
    foreach ($file in $csvResponse.files) {
        Write-Host "   File: $($file.filename)" -ForegroundColor Cyan
        
        # Decode Base64 content
        $csvBytes = [System.Convert]::FromBase64String($file.content)
        $csvContent = [System.Text.Encoding]::UTF8.GetString($csvBytes)
        
        # Show first 5 lines
        $lines = $csvContent -split "`n"
        $previewLines = $lines | Select-Object -First 5
        Write-Host "   Preview (first 5 lines):" -ForegroundColor Gray
        foreach ($line in $previewLines) {
            Write-Host "     $line" -ForegroundColor Gray
        }
        
        if ($lines.Count -gt 5) {
            Write-Host "     ... ($($lines.Count - 5) more lines)" -ForegroundColor Gray
        }
        Write-Host ""
    }
    
} catch {
    Write-Host "   ERROR: $_" -ForegroundColor Red
    if ($_.Exception.Response.StatusCode.Value__ -eq 404) {
        Write-Host "   (No CSV files found in database - this is expected if no data has been processed yet)" -ForegroundColor Yellow
    }
}
Write-Host ""

# Test 4: Save decoded CSV files to disk (optional)
Write-Host "4. Save CSV files to disk? (y/n)" -ForegroundColor Yellow
$saveFiles = Read-Host

if ($saveFiles -eq "y") {
    try {
        $csvResponse = Invoke-RestMethod -Uri "$baseUrl/model/csv" -Method Get -ErrorAction Stop
        
        $outputDir = ".\downloaded_csv_files"
        if (-not (Test-Path $outputDir)) {
            New-Item -ItemType Directory -Path $outputDir | Out-Null
        }
        
        foreach ($file in $csvResponse.files) {
            $csvBytes = [System.Convert]::FromBase64String($file.content)
            $csvContent = [System.Text.Encoding]::UTF8.GetString($csvBytes)
            
            $outputPath = Join-Path $outputDir $file.filename
            $csvContent | Out-File -FilePath $outputPath -Encoding UTF8
            Write-Host "   Saved: $outputPath" -ForegroundColor Green
        }
        
        Write-Host ""
        Write-Host "   All files saved to: $outputDir" -ForegroundColor Green
        
    } catch {
        Write-Host "   ERROR: $_" -ForegroundColor Red
    }
}

Write-Host ""
Write-Host "=== Tests Complete ===" -ForegroundColor Cyan
