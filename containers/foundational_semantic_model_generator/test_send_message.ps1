# Test script to send a message to foundational_semantic_model_generator
# Requires: Install-Module -Name RabbitMQTools

# Konfiguration
$RABBITMQ_URL = "http://localhost:15672"
$RABBITMQ_USER = "admin"
$RABBITMQ_PASS = "admin"
$QUEUE_NAME = "foundation_data_queue"

# Pfade zu Excel-Dateien
$TACTICS_FILE = "src\foundational_semantic_model_generator\input\SMS\tactic-classification-overview.xlsx"
$QA_FILE = "src\foundational_semantic_model_generator\input\SMS\quality-attribute-classification-overview.xlsx"

# Resolve absolute paths
$TACTICS_FILE = Join-Path $PSScriptRoot $TACTICS_FILE
$QA_FILE = Join-Path $PSScriptRoot $QA_FILE

# Dateien zu Base64 kodieren
Write-Host "Kodiere Excel-Dateien..." -ForegroundColor Yellow

if (-not (Test-Path $TACTICS_FILE)) {
    Write-Host "ERROR: Datei nicht gefunden: $TACTICS_FILE" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $QA_FILE)) {
    Write-Host "ERROR: Datei nicht gefunden: $QA_FILE" -ForegroundColor Red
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
    "update-id" = "test-004"
    "update-part" = "1"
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
        Write-Host "  update-id: test-001"
        Write-Host "  update-part: 1"
        Write-Host "`nPruefe den Service-Log fuer die Verarbeitung."
    } else {
        Write-Host "Nachricht konnte nicht geroutet werden!" -ForegroundColor Red
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
}
