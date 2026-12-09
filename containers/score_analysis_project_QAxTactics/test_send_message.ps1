# Test script to send a message to score_analysis_project
# Requires: RabbitMQ HTTP API access

# Konfiguration
$RABBITMQ_URL = "http://localhost:15672"
$RABBITMQ_USER = "admin"
$RABBITMQ_PASS = "admin"
$QUEUE_NAME = "qaXtac_data_queue"

# Pfade zu Excel-Dateien (angepasst an das vorhandene Testdaten)
$TACTICS_FILE = "src\score_analysis_project\data\SMS\data-tactics.xlsx"
$QA_FILE = "src\score_analysis_project\data\SMS\data-quality-attributes.xlsx"

# Resolve absolute paths
$TACTICS_FILE = Join-Path $PSScriptRoot $TACTICS_FILE
$QA_FILE = Join-Path $PSScriptRoot $QA_FILE

# Dateien zu Base64 kodieren
Write-Host "Kodiere Excel-Dateien..." -ForegroundColor Yellow

if (-not (Test-Path $TACTICS_FILE)) {
    Write-Host "ERROR: Datei nicht gefunden: $TACTICS_FILE" -ForegroundColor Red
    Write-Host "Bitte stelle sicher, dass die Excel-Dateien im data/SMS Ordner vorhanden sind." -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path $QA_FILE)) {
    Write-Host "ERROR: Datei nicht gefunden: $QA_FILE" -ForegroundColor Red
    Write-Host "Bitte stelle sicher, dass die Excel-Dateien im data/SMS Ordner vorhanden sind." -ForegroundColor Yellow
    exit 1
}

$tacticsBytes = [System.IO.File]::ReadAllBytes($TACTICS_FILE)
$qaBytes = [System.IO.File]::ReadAllBytes($QA_FILE)

$tacticsB64 = [Convert]::ToBase64String($tacticsBytes)
$qaB64 = [Convert]::ToBase64String($qaBytes)

Write-Host "Tactics file: $($tacticsB64.Length) bytes (base64)" -ForegroundColor Green
Write-Host "QA file: $($qaB64.Length) bytes (base64)" -ForegroundColor Green

# JSON-Body erstellen
$messageBody = @{
    tactics_file = $tacticsB64
    qa_file = $qaB64
} | ConvertTo-Json -Compress

# Base64-encode den Body für die API
$bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($messageBody)
$bodyB64 = [Convert]::ToBase64String($bodyBytes)

# API-Request vorbereiten
$headers = @{
    "update-id" = "1"
    "update-part" = "3"  # Score Analyzer erwartet update-part = 3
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
        Write-Host "  update-id: test-score-001"
        Write-Host "  update-part: 3"
        Write-Host "`nErwartete Ausgabe:"
        Write-Host "  - JSON scores in Queue: qaXtac_score_queue"
        Write-Host "  - CSV scores in Queue: qaXtac_score_csv_queue"
        Write-Host "`nPruefe den Service-Log fuer die Verarbeitung."
    } else {
        Write-Host "Nachricht konnte nicht geroutet werden!" -ForegroundColor Red
        Write-Host "Stelle sicher, dass die Queue existiert und der Service laeuft." -ForegroundColor Yellow
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "`nStelle sicher, dass:" -ForegroundColor Yellow
    Write-Host "  1. RabbitMQ laeuft (docker-compose up -d rabbitmq)" -ForegroundColor Yellow
    Write-Host "  2. Die Queue existiert (docker-compose up -d score-analysis-project)" -ForegroundColor Yellow
}
