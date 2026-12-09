param(
    [Parameter(Mandatory=$true)]
    [string]$UpdateId
)

$ErrorActionPreference = "Stop"

# Service URL
$ServiceUrl = "http://localhost:8007"

Write-Host "==================================" -ForegroundColor Cyan
Write-Host "Status Manager - Status Abfrage" -ForegroundColor Cyan
Write-Host "==================================" -ForegroundColor Cyan
Write-Host ""

# 1. Health-Check
Write-Host "1. Health-Check..." -ForegroundColor Yellow
try {
    $health = Invoke-RestMethod -Uri "$ServiceUrl/health" -Method GET
    Write-Host "   Status: $($health.status)" -ForegroundColor Green
    Write-Host "   RabbitMQ: $($health.rabbitmq)" -ForegroundColor Green
    Write-Host "   Consumer: $($health.consumer)" -ForegroundColor Green
    Write-Host "   Cache Size: $($health.cache_size)" -ForegroundColor Green
    if ($health.cached_update_ids -and $health.cached_update_ids.Count -gt 0) {
        Write-Host "   Cached IDs: $($health.cached_update_ids -join ', ')" -ForegroundColor Green
    }
    Write-Host ""
} catch {
    Write-Host "   ERROR: Service nicht erreichbar oder unhealthy!" -ForegroundColor Red
    Write-Host "   Details: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

# 2. Status abfragen
Write-Host "2. Status f�r update_id='$UpdateId' abfragen..." -ForegroundColor Yellow
try {
    $status = Invoke-RestMethod -Uri "$ServiceUrl/model/update/status?update_id=$UpdateId" -Method GET
    
    Write-Host ""
    Write-Host "   Overall Status: $($status.overall_status)" -ForegroundColor $(
        if ($status.overall_status -eq "completed") { "Green" }
        elseif ($status.overall_status -eq "failed") { "Red" }
        else { "Yellow" }
    )
    Write-Host "   Initiated At: $($status.initiated_at)" -ForegroundColor White
    Write-Host "   Last Updated: $($status.last_updated)" -ForegroundColor White
    
    if ($status.current_service) {
        Write-Host "   Current Service: $($status.current_service)" -ForegroundColor Cyan
    }
    
    Write-Host "   Has Errors: $($status.has_errors)" -ForegroundColor $(if ($status.has_errors) { "Red" } else { "Green" })
    
    if ($status.error_details) {
        Write-Host "   Error Details: $($status.error_details)" -ForegroundColor Red
    }
    
    Write-Host "   DB Written: $($status.is_db_written)" -ForegroundColor $(if ($status.is_db_written) { "Green" } else { "Gray" })
    
    Write-Host ""
    Write-Host "   Events ($($status.events.Count)):" -ForegroundColor Yellow
    foreach ($event in $status.events) {
        $eventColor = switch ($event.event_type) {
            "PROCESSING" { "Cyan" }
            "COMPLETED" { "Green" }
            "ERROR" { "Red" }
            default { "White" }
        }
        Write-Host "     [$($event.timestamp)] $($event.service) - $($event.event_type)" -ForegroundColor $eventColor
        if ($event.error_details) {
            Write-Host "       Error: $($event.error_details)" -ForegroundColor Red
        }
    }
    
    Write-Host ""
    Write-Host "==================================" -ForegroundColor Green
    Write-Host "Status erfolgreich abgerufen!" -ForegroundColor Green
    Write-Host "==================================" -ForegroundColor Green
    
} catch {
    if ($_.Exception.Response.StatusCode -eq 404) {
        Write-Host ""
        Write-Host "   Update ID '$UpdateId' nicht im Cache gefunden!" -ForegroundColor Yellow
        Write-Host "   M�gliche Gr�nde:" -ForegroundColor Gray
        Write-Host "   - Keine Events f�r diese ID empfangen" -ForegroundColor Gray
        Write-Host "   - ID wurde aus FIFO Cache entfernt (max. 10 Eintr�ge)" -ForegroundColor Gray
        Write-Host "   - Service wurde neugestartet (In-Memory Cache)" -ForegroundColor Gray
        Write-Host ""
    } else {
        Write-Host "   ERROR: $($_.Exception.Message)" -ForegroundColor Red
    }
    exit 1
}
