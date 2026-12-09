# Test script to send a message to score_analysis_project_TacticsxTactics
# Requires: RabbitMQ HTTP API access

# Konfiguration
$RABBITMQ_URL = "http://localhost:15672"
$RABBITMQ_USER = "admin"
$RABBITMQ_PASS = "admin"
$QUEUE_NAME = "tacXtac_data_queue"

# Pfad zu Excel-Datei (angepasst an das vorhandene Testdaten)
$TACTICS_FILE = "src\score_analysis_project\data\SMS\data-tactics.xlsx"

# Resolve absolute path
$TACTICS_FILE = Join-Path $PSScriptRoot $TACTICS_FILE

# Datei zu Base64 kodieren
Write-Host "Kodiere Excel-Datei..." -ForegroundColor Yellow

if (-not (Test-Path $TACTICS_FILE)) {
    Write-Host "ERROR: Datei nicht gefunden: $TACTICS_FILE" -ForegroundColor Red
    Write-Host "Bitte stelle sicher, dass die Excel-Datei im data/SMS Ordner vorhanden ist." -ForegroundColor Yellow
    exit 1
}

$tacticsBytes = [System.IO.File]::ReadAllBytes($TACTICS_FILE)
$tacticsB64 = [Convert]::ToBase64String($tacticsBytes)

Write-Host "Tactics file: $($tacticsB64.Length) bytes (base64)" -ForegroundColor Green

# JSON-Body erstellen
$messageBody = @{
    tactics_file = $tacticsB64
} | ConvertTo-Json -Compress

# Base64-encode den Body für die API
$bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($messageBody)
$bodyB64 = [Convert]::ToBase64String($bodyBytes)

# API-Request vorbereiten
$headers = @{
    "update-id" = "1"
    "update-part" = "2"  # TacticsxTactics Score Analyzer erwartet update-part = 2
}

$payload = @{
    properties = @{
        delivery_mode = 2
        headers = $headers
    }
    routing_key = $QUEUE_NAME
    payload = $bodyB64
    payload_encoding = "base64"
} | ConvertTo-Json -Depth 5

# Authentifizierung
$securePassword = ConvertTo-SecureString $RABBITMQ_PASS -AsPlainText -Force
$credential = New-Object System.Management.Automation.PSCredential($RABBITMQ_USER, $securePassword)

# Nachricht senden via RabbitMQ HTTP API
Write-Host "`nSende Nachricht an RabbitMQ..." -ForegroundColor Yellow

try {
    $response = Invoke-RestMethod `
        -Uri "$RABBITMQ_URL/api/exchanges/%2F/amq.default/publish" `
        -Method Post `
        -Credential $credential `
        -ContentType "application/json" `
        -Body $payload

    if ($response.routed) {
        Write-Host "Nachricht erfolgreich gesendet!" -ForegroundColor Green
        Write-Host "`nNachricht-Details:" -ForegroundColor Cyan
        Write-Host "  Queue: $QUEUE_NAME"
        Write-Host "  update-id: test-tacxtac-001"
        Write-Host "  update-part: 2"
        Write-Host "`nErwartete Ausgabe:"
        Write-Host "  - JSON scores in Queue: tacXtac_score_queue"
        Write-Host "  - CSV scores in Queue: tacXtac_score_csv_queue"
        Write-Host "`nPruefe den Service-Log fuer die Verarbeitung."
    } else {
        Write-Host "Nachricht konnte nicht geroutet werden!" -ForegroundColor Red
        Write-Host "Stelle sicher, dass die Queue existiert und der Service laeuft." -ForegroundColor Yellow
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "`nStelle sicher, dass:" -ForegroundColor Yellow
    Write-Host "  1. RabbitMQ laeuft (docker-compose up -d rabbitmq)" -ForegroundColor Yellow
    Write-Host "  2. Der Service laeuft (docker-compose up -d score-analysis-project-tacxtac)" -ForegroundColor Yellow
    Write-Host "  3. Die RabbitMQ Management API erreichbar ist ($RABBITMQ_URL)" -ForegroundColor Yellow
}
