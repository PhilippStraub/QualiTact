<#
.SYNOPSIS
    Testet das Restart-Handling des Semantic Model Status Managers

.DESCRIPTION
    Dieses Skript sendet Status-Events, die einen Neustart simulieren:
    1. Erste Verarbeitung mit Fehler
    2. Neustart mit gleicher update_id
    3. Verifiziert, dass alte Events gelöscht wurden

.PARAMETER UpdateId
    Die Update-ID für den Test (default: "restart-test-{timestamp}")

.PARAMETER RabbitMqHost
    RabbitMQ Host (default: localhost)

.PARAMETER RabbitMqPort
    RabbitMQ Management Port (default: 15672)

.PARAMETER Exchange
    RabbitMQ Exchange Name (default: semantic_model.status)

.PARAMETER RoutingKey
    RabbitMQ Routing Key (default: updates)

.EXAMPLE
    .\test_restart_scenario.ps1
    
.EXAMPLE
    .\test_restart_scenario.ps1 -UpdateId "my-test-123"
#>

param(
    [string]$UpdateId = "restart-test-$(Get-Date -Format 'yyyyMMdd-HHmmss')",
    [string]$RabbitMqHost = "localhost",
    [int]$RabbitMqPort = 15672,
    [string]$Exchange = "semantic_model.status",
    [string]$RoutingKey = "updates",
    [string]$StatusManagerUrl = "http://localhost:8007"
)

# Colors for output
function Write-Success { Write-Host $args -ForegroundColor Green }
function Write-Info { Write-Host $args -ForegroundColor Cyan }
function Write-Warning { Write-Host $args -ForegroundColor Yellow }
function Write-Error { Write-Host $args -ForegroundColor Red }

# Function to publish a status event to RabbitMQ
function Publish-StatusEvent {
    param(
        [string]$UpdateId,
        [string]$EventType,
        [string]$ServiceName,
        [hashtable]$Metadata = $null
    )
    
    $timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
    
    $payload = @{
        update_id = $UpdateId
        timestamp = $timestamp
        event_type = $EventType
        service_name = $ServiceName
    }
    
    if ($Metadata) {
        $payload.metadata = $Metadata
    }
    
    $body = $payload | ConvertTo-Json -Compress
    $base64Body = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($body))
    
    $publishPayload = @{
        properties = @{}
        routing_key = $RoutingKey
        payload = $base64Body
        payload_encoding = "base64"
    } | ConvertTo-Json
    
    Write-Info "  Publishing: $ServiceName - $EventType"
    
    $response = Invoke-RestMethod `
        -Uri "http://$RabbitMqHost:$RabbitMqPort/api/exchanges/%2F/$Exchange/publish" `
        -Method POST `
        -ContentType "application/json" `
        -Headers @{Authorization = "Basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("admin:admin"))} `
        -Body $publishPayload
    
    if ($response.routed -eq $false) {
        Write-Error "    Failed to route message!"
        return $false
    }
    
    return $true
}

# Function to query status
function Get-UpdateStatus {
    param([string]$UpdateId)
    
    try {
        $response = Invoke-RestMethod `
            -Uri "$StatusManagerUrl/model/update/status?update_id=$UpdateId" `
            -Method GET
        
        return $response
    }
    catch {
        if ($_.Exception.Response.StatusCode -eq 404) {
            return $null
        }
        throw
    }
}

# Main test script
Write-Host "=====================================" -ForegroundColor Magenta
Write-Host "  Restart Handling Test" -ForegroundColor Magenta
Write-Host "=====================================" -ForegroundColor Magenta
Write-Host ""
Write-Info "Update-ID: $UpdateId"
Write-Host ""

# Scenario 1: First run with error
Write-Host "-----------------------------------" -ForegroundColor Yellow
Write-Info "Scenario 1: Erste Verarbeitung (mit Fehler)"
Write-Host "-----------------------------------" -ForegroundColor Yellow

Write-Info "Schritt 1: semantic_model_data_receptor startet"
Publish-StatusEvent -UpdateId $UpdateId -EventType "PROCESSING" -ServiceName "semantic_model_data_receptor"
Start-Sleep -Milliseconds 500

Write-Info "Schritt 2: semantic_model_data_receptor abgeschlossen"
Publish-StatusEvent -UpdateId $UpdateId -EventType "COMPLETED" -ServiceName "semantic_model_data_receptor"
Start-Sleep -Milliseconds 500

Write-Info "Schritt 3: foundational_semantic_model_generator startet"
Publish-StatusEvent -UpdateId $UpdateId -EventType "PROCESSING" -ServiceName "foundational_semantic_model_generator"
Start-Sleep -Milliseconds 500

Write-Info "Schritt 4: foundational_semantic_model_generator ERROR"
Publish-StatusEvent -UpdateId $UpdateId -EventType "ERROR" -ServiceName "foundational_semantic_model_generator" `
    -Metadata @{error_details = "Test error: File processing failed"}
Start-Sleep -Milliseconds 500

Write-Host ""
Write-Info "Status nach erster Verarbeitung:"
$status1 = Get-UpdateStatus -UpdateId $UpdateId
if ($status1) {
    Write-Success "  Status: $($status1.overall_status)"
    Write-Success "  Events: $($status1.events.Count)"
    Write-Success "  Has Errors: $($status1.has_errors)"
    Write-Success "  Error Details: $($status1.error_details)"
    
    Write-Host ""
    Write-Info "  Event-Timeline:"
    foreach ($event in $status1.events) {
        Write-Host "    - $($event.timestamp): $($event.service) - $($event.event_type)"
    }
} else {
    Write-Error "  Status nicht gefunden!"
}

Write-Host ""
Start-Sleep -Seconds 2

# Scenario 2: Restart with same update_id
Write-Host "-----------------------------------" -ForegroundColor Yellow
Write-Info "Scenario 2: Neustart (gleiche update_id)"
Write-Host "-----------------------------------" -ForegroundColor Yellow

Write-Info "Schritt 1: Nutzer sendet erneut - semantic_model_data_receptor PROCESSING"
Write-Warning "  → Dies sollte den Cache automatisch löschen!"
Publish-StatusEvent -UpdateId $UpdateId -EventType "PROCESSING" -ServiceName "semantic_model_data_receptor"
Start-Sleep -Milliseconds 1000

Write-Host ""
Write-Info "Status nach Neustart:"
$status2 = Get-UpdateStatus -UpdateId $UpdateId
if ($status2) {
    Write-Success "  Status: $($status2.overall_status)"
    Write-Success "  Events: $($status2.events.Count)"
    Write-Success "  Has Errors: $($status2.has_errors)"
    
    Write-Host ""
    Write-Info "  Event-Timeline:"
    foreach ($event in $status2.events) {
        Write-Host "    - $($event.timestamp): $($event.service) - $($event.event_type)"
    }
    
    Write-Host ""
    if ($status2.events.Count -eq 1) {
        Write-Success "✓ ERFOLG: Cache wurde korrekt gelöscht (nur 1 Event vorhanden)"
    } else {
        Write-Error "✗ FEHLER: Cache wurde NICHT gelöscht ($($status2.events.Count) Events vorhanden)"
    }
    
    if ($status2.overall_status -eq "processing") {
        Write-Success "✓ ERFOLG: Status ist 'processing' (nicht mehr 'failed')"
    } else {
        Write-Error "✗ FEHLER: Status ist '$($status2.overall_status)' (erwartet: 'processing')"
    }
    
    if (-not $status2.has_errors) {
        Write-Success "✓ ERFOLG: Keine Fehler mehr vorhanden"
    } else {
        Write-Error "✗ FEHLER: Fehler sind noch vorhanden"
    }
    
} else {
    Write-Error "  Status nicht gefunden!"
}

Write-Host ""
Write-Host "=====================================" -ForegroundColor Magenta
Write-Host "  Test abgeschlossen" -ForegroundColor Magenta
Write-Host "=====================================" -ForegroundColor Magenta
