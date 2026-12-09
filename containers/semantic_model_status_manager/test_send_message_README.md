# Test-Script für Status Manager

## Voraussetzungen
- RabbitMQ läuft (docker-compose up rabbitmq)
- Status Manager läuft (docker-compose up semantic-model-status-manager)

## Manuelle Tests

### 1. Health-Check
```powershell
Invoke-RestMethod -Uri "http://localhost:8007/health" -Method GET | ConvertTo-Json -Depth 10
```

### 2. Status-Event manuell senden (via RabbitMQ Management UI)

Öffne: http://localhost:15672 (admin/admin)
- Gehe zu **Exchanges** → `semantic_model.status`
- Publish Message:
  - Routing Key: `updates`
  - Payload:
    ```json
    {
      "update_id": "test123",
      "timestamp": "2026-02-11T10:30:00Z",
      "event_type": "PROCESSING",
      "service_name": "semantic_model_data_receptor",
      "metadata": null
    }
    ```

### 3. Status abfragen
```powershell
Invoke-RestMethod -Uri "http://localhost:8007/model/update/status?update_id=test123" -Method GET | ConvertTo-Json -Depth 10
```

### 4. Vollständiger Test-Flow
Sende mehrere Events für denselben update_id:

```powershell
# Event 1: PROCESSING
# (Über RabbitMQ UI wie oben)

# Event 2: COMPLETED
{
  "update_id": "test123",
  "timestamp": "2026-02-11T10:31:00Z",
  "event_type": "COMPLETED",
  "service_name": "semantic_model_data_receptor",
  "metadata": null
}

# Event 3: PROCESSING (nächster Service)
{
  "update_id": "test123",
  "timestamp": "2026-02-11T10:32:00Z",
  "event_type": "PROCESSING",
  "service_name": "foundational_semantic_model_generator",
  "metadata": null
}

# Status abfragen
Invoke-RestMethod -Uri "http://localhost:8007/model/update/status?update_id=test123" -Method GET | ConvertTo-Json -Depth 10
```

### 5. FIFO Cache Test
```powershell
# Sende 11 verschiedene update_ids (test1 bis test11)
# Die erste (test1) sollte aus dem Cache entfernt werden

# Prüfe Cache-Status über Health-Check
$health = Invoke-RestMethod -Uri "http://localhost:8007/health" -Method GET
Write-Host "Cache Size: $($health.cache_size)"
Write-Host "Cached IDs: $($health.cached_update_ids -join ', ')"
```

### 6. Error-Event Test
```json
{
  "update_id": "error_test",
  "timestamp": "2026-02-11T10:40:00Z",
  "event_type": "ERROR",
  "service_name": "semantic_model_data_receptor",
  "metadata": {
    "error_details": "File not found: test.xlsx"
  }
}
```

## Erwartete Ergebnisse

### Health-Check
- `status: "ok"`
- `rabbitmq: "connected"`
- `consumer: "initialized"`
- `cache_size: 0-10`

### Status-Abfrage (Processing)
- `overall_status: "processing"`
- `current_service: "foundational_semantic_model_generator"`
- `has_errors: false`
- `is_db_written: false`

### Status-Abfrage (Completed)
- `overall_status: "completed"`
- `current_service: null`
- `is_db_written: true` (wenn semantic_model_aggregator COMPLETED)

### Status-Abfrage (Failed)
- `overall_status: "failed"`
- `has_errors: true`
- `error_details: "File not found: test.xlsx"`

## Debugging

### Logs anzeigen
```bash
docker-compose logs -f semantic-model-status-manager
```

### RabbitMQ prüfen
```bash
# Queues anzeigen
docker-compose exec rabbitmq rabbitmqctl list_queues

# Exchange anzeigen
docker-compose exec rabbitmq rabbitmqctl list_exchanges

# Bindings anzeigen
docker-compose exec rabbitmq rabbitmqctl list_bindings
```
