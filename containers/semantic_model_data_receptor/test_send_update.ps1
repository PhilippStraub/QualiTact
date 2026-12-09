# Test Script für Semantic Model Data Receptor
# Sendet Excel-Dateien an /model/update

# Konfiguration - passen Sie diese Werte an
$Url = "http://localhost:8006/model/update"
$UpdateId = "update-123"  # HIER DIE UPDATE-ID ANPASSEN

# Pfad relativ zum Skript-Verzeichnis (nicht zum aktuellen Arbeitsverzeichnis)
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$FilesDir = Join-Path $ScriptDir "test_files_SMS+Multicase"

Write-Host "================================" -ForegroundColor Cyan
Write-Host "Semantic Model Data Receptor Test" -ForegroundColor Cyan
Write-Host "================================" -ForegroundColor Cyan
Write-Host ""

# Prüfe ob Service erreichbar ist
Write-Host "Checking service health..." -ForegroundColor Yellow
try {
    $healthUrl = $Url -replace "/model/update", "/health"
    $health = Invoke-RestMethod -Uri $healthUrl -Method Get
    Write-Host "Service Status: $($health.status)" -ForegroundColor Green
    Write-Host "RabbitMQ: $($health.rabbitmq)" -ForegroundColor Green
    Write-Host "Dispatcher: $($health.dispatcher)" -ForegroundColor Green
    Write-Host ""
} catch {
    Write-Host "ERROR: Service not reachable at $healthUrl" -ForegroundColor Red
    Write-Host "Make sure the service is running." -ForegroundColor Red
    exit 1
}

# Prüfe ob Dateien existieren
$requiredFiles = @(
    "quality-attribute-classification-overview.xlsx",
    "tactic-classification-overview.xlsx",
    "data-quality-attributes.xlsx",
    "data-tactics.xlsx"
)

Write-Host "Checking for Excel files in: $FilesDir" -ForegroundColor Yellow
Write-Host "(Absolute path: $(Resolve-Path $FilesDir -ErrorAction SilentlyContinue))" -ForegroundColor Gray
Write-Host ""

$missingFiles = @()
foreach ($file in $requiredFiles) {
    $filePath = Join-Path $FilesDir $file
    if (-not (Test-Path $filePath)) {
        $missingFiles += $file
        Write-Host "  Missing: $file" -ForegroundColor Red
    } else {
        $fileSize = (Get-Item $filePath).Length
        Write-Host "  Found: $file ($fileSize bytes)" -ForegroundColor Green
    }
}

if ($missingFiles.Count -gt 0) {
    Write-Host ""
    Write-Host "ERROR: Missing files in '$FilesDir':" -ForegroundColor Red
    foreach ($file in $missingFiles) {
        Write-Host "  - $file" -ForegroundColor Red
    }
    Write-Host ""
    Write-Host "Please create the directory and place the 4 required Excel files there:" -ForegroundColor Yellow
    Write-Host "  mkdir `"$FilesDir`"" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "Then copy these files into it:" -ForegroundColor Yellow
    foreach ($file in $requiredFiles) {
        Write-Host "  - $file" -ForegroundColor Cyan
    }
    exit 1
}

Write-Host ""

# Uploade Dateien
Write-Host "Uploading files to $Url..." -ForegroundColor Yellow
Write-Host "Update ID: $UpdateId" -ForegroundColor Cyan
Write-Host ""

try {
    # Verwende HttpClient für robustes Multipart-Upload
    Add-Type -AssemblyName System.Net.Http
    
    $httpClient = New-Object System.Net.Http.HttpClient
    $formContent = New-Object System.Net.Http.MultipartFormDataContent
    
    # Update-ID hinzufügen
    $stringContent = New-Object System.Net.Http.StringContent($UpdateId)
    $formContent.Add($stringContent, "update_id")
    
    # Dateien hinzufügen
    $fileFields = @{
        "quality-attribute-classification-overview.xlsx" = Join-Path $FilesDir "quality-attribute-classification-overview.xlsx"
        "tactic-classification-overview.xlsx" = Join-Path $FilesDir "tactic-classification-overview.xlsx"
        "data-quality-attributes.xlsx" = Join-Path $FilesDir "data-quality-attributes.xlsx"
        "data-tactics.xlsx" = Join-Path $FilesDir "data-tactics.xlsx"
    }
    
    foreach ($fieldName in $fileFields.Keys) {
        $filePath = $fileFields[$fieldName]
        $fileName = Split-Path $filePath -Leaf
        $fileBytes = [System.IO.File]::ReadAllBytes($filePath)
        
        $fileContent = New-Object System.Net.Http.ByteArrayContent -ArgumentList @(,$fileBytes)
        $fileContent.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        $formContent.Add($fileContent, $fieldName, $fileName)
    }
    
    # Request senden
    $result = $httpClient.PostAsync($Url, $formContent).Result
    $responseContent = $result.Content.ReadAsStringAsync().Result
    
    if ($result.IsSuccessStatusCode) {
        $response = $responseContent | ConvertFrom-Json
        
        Write-Host "================================" -ForegroundColor Green
        Write-Host "SUCCESS!" -ForegroundColor Green
        Write-Host "================================" -ForegroundColor Green
        Write-Host ""
        Write-Host "Response:" -ForegroundColor Cyan
        Write-Host "  Status: $($response.status)" -ForegroundColor Green
        Write-Host "  Update ID: $($response.update_id)" -ForegroundColor Green
        Write-Host "  Message: $($response.message)" -ForegroundColor Green
        Write-Host "  Queues Published:" -ForegroundColor Green
        foreach ($queue in $response.queues_published) {
            Write-Host "    - $queue" -ForegroundColor Green
        }
        Write-Host ""
    } else {
        throw "HTTP $($result.StatusCode): $responseContent"
    }
    
    # Cleanup
    $httpClient.Dispose()
    $formContent.Dispose()
    
} catch {
    Write-Host "================================" -ForegroundColor Red
    Write-Host "ERROR!" -ForegroundColor Red
    Write-Host "================================" -ForegroundColor Red
    Write-Host ""
    
    if ($_.Exception.Response) {
        Write-Host "Status Code: $($_.Exception.Response.StatusCode.value__)" -ForegroundColor Red
    }
    
    Write-Host "Error Message: $($_.Exception.Message)" -ForegroundColor Red
    
    if ($_.ErrorDetails.Message) {
        Write-Host ""
        Write-Host "Error Details:" -ForegroundColor Yellow
        try {
            $errorDetails = $_.ErrorDetails.Message | ConvertFrom-Json
            $errorDetails | ConvertTo-Json -Depth 10 | Write-Host
        } catch {
            Write-Host $_.ErrorDetails.Message
        }
    }
    
    Write-Host ""
}
