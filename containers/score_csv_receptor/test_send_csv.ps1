# Test script to send CSV messages directly to score_csv_provider
# Simulates messages that would normally come from score analysis services

# Configuration
$RABBITMQ_URL = "http://localhost:15672"
$RABBITMQ_USER = "admin"
$RABBITMQ_PASS = "admin"

# Test update ID
$UPDATE_ID = "test-csv-$(Get-Date -Format 'yyyyMMdd-HHmmss')"

Write-Host "=== Score CSV Provider Test ===" -ForegroundColor Cyan
Write-Host "Update ID: $UPDATE_ID" -ForegroundColor Yellow
Write-Host ""

# Create sample CSV data
$csvDataPart2 = @"
tactic1,tactic2,score,support,confidence,lift
Tactic_A,Tactic_B,0.85,12,0.75,1.2
Tactic_B,Tactic_C,0.72,8,0.68,1.1
Tactic_C,Tactic_A,0.91,15,0.82,1.3
"@

$csvDataPart3 = @"
qa,tactic,score,support,confidence,lift
Performance,Tactic_A,0.88,10,0.79,1.25
Security,Tactic_B,0.76,7,0.71,1.15
Reliability,Tactic_C,0.93,13,0.85,1.35
"@

Write-Host "Sample CSV Data Created:" -ForegroundColor Green
Write-Host "  Part 2 (TacticsxTactics): $($csvDataPart2.Length) bytes" -ForegroundColor Gray
Write-Host "  Part 3 (QAxTactics): $($csvDataPart3.Length) bytes" -ForegroundColor Gray
Write-Host ""

# Function to send a message
function Send-CSVMessage {
    param(
        [string]$QueueName,
        [string]$CSVData,
        [int]$UpdatePart,
        [string]$UpdateId
    )

    # Encode CSV data as base64
    $csvBytes = [System.Text.Encoding]::UTF8.GetBytes($CSVData)
    $csvB64 = [Convert]::ToBase64String($csvBytes)

    # Headers
    $headers = @{
        "update-id" = $UpdateId
        "update-part" = $UpdatePart
    }

    # API payload
    $payload = @{
        properties = @{
            delivery_mode = 2
            headers = $headers
            content_type = "text/csv"
        }
        routing_key = $QueueName
        payload = $csvB64
        payload_encoding = "base64"
    } | ConvertTo-Json -Depth 5

    # Authentication
    $securePassword = ConvertTo-SecureString $RABBITMQ_PASS -AsPlainText -Force
    $credential = New-Object System.Management.Automation.PSCredential($RABBITMQ_USER, $securePassword)

    # Send message
    try {
        $response = Invoke-RestMethod `
            -Uri "$RABBITMQ_URL/api/exchanges/%2F/amq.default/publish" `
            -Method Post `
            -Credential $credential `
            -ContentType "application/json" `
            -Body $payload

        if ($response.routed) {
            Write-Host "[OK] Message sent to $QueueName (part $UpdatePart)" -ForegroundColor Green
            return $true
        } else {
            Write-Host "[ERROR] Message NOT routed to $QueueName" -ForegroundColor Red
            Write-Host "  Make sure the queue exists and score-csv-receptor is running." -ForegroundColor Yellow
            return $false
        }
    } catch {
        Write-Host "[ERROR] Failed to send message: $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }
}

# Send both messages
Write-Host "Sending CSV messages to RabbitMQ..." -ForegroundColor Yellow
Write-Host ""

# Send Part 2 (TacticsxTactics)
$result1 = Send-CSVMessage `
    -QueueName "tacXtac_score_csv_queue" `
    -CSVData $csvDataPart2 `
    -UpdatePart 2 `
    -UpdateId $UPDATE_ID

Start-Sleep -Seconds 1

# Send Part 3 (QAxTactics)
$result2 = Send-CSVMessage `
    -QueueName "qaXtac_score_csv_queue" `
    -CSVData $csvDataPart3 `
    -UpdatePart 3 `
    -UpdateId $UPDATE_ID

Write-Host ""

# Check results
if ($result1 -and $result2) {
    Write-Host "=== Test SUCCESSFUL ===" -ForegroundColor Green
    Write-Host ""
    Write-Host "What should happen next:" -ForegroundColor Cyan
    Write-Host "  1. score-csv-receptor receives both messages" -ForegroundColor Gray
    Write-Host "  2. Buffers them until both parts (2 and 3) are present" -ForegroundColor Gray
    Write-Host "  3. Deletes old versions from GridFS" -ForegroundColor Gray
    Write-Host "  4. Stores both CSV files in MongoDB GridFS" -ForegroundColor Gray
    Write-Host ""
    Write-Host "Verify storage:" -ForegroundColor Yellow
    Write-Host "  docker logs score-csv-receptor -f" -ForegroundColor White
    Write-Host ""
    Write-Host "Check MongoDB:" -ForegroundColor Yellow
    Write-Host "  docker exec -it mongodb mongosh -u admin -p admin" -ForegroundColor White
    Write-Host "  use qualitact" -ForegroundColor White
    Write-Host "  db.fs.files.find({\"metadata.update_id\": \"$UPDATE_ID\"}).pretty()" -ForegroundColor White
    Write-Host ""
    Write-Host "Expected files in GridFS:" -ForegroundColor Cyan
    Write-Host "  - tacXtac_scores_$UPDATE_ID.csv" -ForegroundColor Gray
    Write-Host "  - qaXtac_scores_$UPDATE_ID.csv" -ForegroundColor Gray
} else {
    Write-Host "=== Test FAILED ===" -ForegroundColor Red
    Write-Host ""
    Write-Host "Troubleshooting:" -ForegroundColor Yellow
    Write-Host "  1. Check if RabbitMQ is running:" -ForegroundColor Gray
    Write-Host "     docker ps | grep rabbitmq" -ForegroundColor White
    Write-Host ""
    Write-Host "  2. Check if score-csv-provider is running:" -ForegroundColor Gray
    Write-Host "     docker ps | grep score-csv-receptor" -ForegroundColor White
    Write-Host ""
    Write-Host "  3. Check service health:" -ForegroundColor Gray
    Write-Host "     curl http://localhost:8005/health" -ForegroundColor White
    Write-Host ""
    Write-Host "  4. Check logs:" -ForegroundColor Gray
    Write-Host "     docker logs score-csv-receptor --tail 50" -ForegroundColor White
}

Write-Host ""
Write-Host "=== End of Test ===" -ForegroundColor Cyan
