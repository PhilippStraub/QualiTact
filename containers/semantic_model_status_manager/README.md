# Semantic Model Status Manager

**Microservice für Status-Tracking des Semantic Model Creation Prozesses**

## Übersicht

Dieser Service sammelt Status-Updates von allen Services im Semantic Model Creation Flow über RabbitMQ und stellt eine REST API bereit, um den aktuellen Status eines Updates abzufragen.

## Features

- ✅ **RabbitMQ Topic Consumer**: Hört auf `semantic_model.status.updates`
- ✅ **In-Memory FIFO Cache**: Max. 10 update_ids gleichzeitig (älteste wird automatisch entfernt)
- ✅ **REST API**: Status-Abfrage via `/model/update/status?update_id={id}`
- ✅ **Health-Check**: `/health` Endpoint mit RabbitMQ und Cache Status
- ✅ **Docker**: Vollständig containerisiert mit docker-compose Integration

## Architektur

### Event-Flow

```
Services (7x) 
   │
   ├─> PROCESSING Event ──┐
   ├─> COMPLETED Event ───┤
   └─> ERROR Event ────────┤
                           │
                           ▼
                   RabbitMQ Topic Exchange
                   semantic_model.status
                           │
                           ▼
              Status Manager (Consumer)
                           │
                           ▼
                  FIFO Cache (max 10)
                           │
                           ▼
                   REST API Endpoint
```

### Event-Schema

```json
{
  "update_id": "unique-update-identifier",
  "timestamp": "2026-02-11T10:30:00Z",
  "event_type": "PROCESSING | COMPLETED | ERROR",
  "service_name": "semantic_model_data_receptor | ...",
  "metadata": {
    "error_details": "..."  // nur bei ERROR
  }
}
```

## API Endpoints

### GET /model/update/status

**Query Parameter:**
- `update_id` (required): Unique identifier for the update

**Response (200 OK):**
```json
{
  "update_id": "xyz123",
  "overall_status": "processing | completed | failed",
  "initiated_at": "2026-02-11T10:30:00Z",
  "last_updated": "2026-02-11T10:35:00Z",
  "current_service": "foundational_semantic_model_generator",
  "events": [
    {
      "timestamp": "2026-02-11T10:30:00Z",
      "event_type": "PROCESSING",
      "service": "semantic_model_data_receptor",
      "error_details": null
    }
  ],
  "has_errors": false,
  "error_details": null,
  "is_db_written": false
}
```

**Response (404 Not Found):**
```json
{
  "detail": "Update ID 'xyz123' not found in cache"
}
```

### GET /health

**Response (200 OK):**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "consumer": "initialized",
  "queue_name": "status_manager_queue",
  "cache_size": 3,
  "cached_update_ids": ["update1", "update2", "update3"]
}
```

## Konfiguration

### Umgebungsvariablen

| Variable | Default | Beschreibung |
|----------|---------|--------------|
| `RABBITMQ_URL` | *required* | RabbitMQ Connection URL |
| `STATUS_TOPIC_EXCHANGE` | `semantic_model.status` | Topic Exchange Name |
| `STATUS_TOPIC_ROUTING_KEY` | `updates` | Routing Key für Binding |
| `STATUS_QUEUE_NAME` | `status_manager_queue` | Queue Name |
| `MAX_CACHED_UPDATES` | `10` | Max. Anzahl gecachter update_ids |
| `LOG_LEVEL` | `INFO` | Logging Level |

## Docker Deployment

### Mit Docker Compose (empfohlen)

```bash
# Service starten
docker-compose up -d semantic-model-status-manager

# Service neu bauen
docker-compose up -d --build semantic-model-status-manager

# Logs anzeigen
docker-compose logs -f semantic-model-status-manager
```

### Standalone Docker

```bash
# Build
cd semantic_model_status_manager
docker build -t semantic-model-status-manager .

# Run
docker run -d \
  -p 8007:8000 \
  -e RABBITMQ_URL="amqp://admin:admin@rabbitmq:5672/" \
  semantic-model-status-manager
```

## Entwicklung

### Lokale Installation

```bash
# Poetry installieren (falls nicht vorhanden)
pip install poetry

# Dependencies installieren
poetry install

# Service starten
poetry run python -m semantic_model_status_manager.main
```

### Testen

```powershell
# Status-Event manuell senden (RabbitMQ muss laufen)
.\test_send_status.ps1 -UpdateId "test123"

# Status abfragen
.\test_query_status.ps1 -UpdateId "test123"

# Health-Check
curl http://localhost:8007/health
```

## Cache-Verwaltung

Der Service verwendet einen **FIFO Cache** mit max. 10 Einträgen:

- **Neues update_id**: Wird ans Ende des Cache angefügt
- **Cache voll**: Ältester Eintrag wird automatisch entfernt
- **Zugriff**: Verschiebung ans Ende (LRU-ähnlich)

### Restart-Handling

**Automatische Cache-Löschung bei Neuversuchen:**

Wenn ein Nutzer versehentlich zweimal ein Update mit derselben `update_id` sendet (z.B. wegen eines Fehlers oder Neustarts), erkennt der Service dies automatisch und löscht die alten Cache-Daten:

- **Trigger**: PROCESSING Event von `semantic_model_data_receptor` für bereits existierende `update_id`
- **Aktion**: Alle bisherigen Events für diese `update_id` werden gelöscht
- **Ergebnis**: Der Status beginnt beim neuen Versuch von vorne

**Beispiel:**
```
1. Erster Versuch:
   - data_receptor PROCESSING → generator PROCESSING → generator ERROR
   - Status: "failed"

2. Nutzer sendet erneut (gleiche update_id):
   - data_receptor PROCESSING (neu)
   → Cache für update_id wird automatisch geleert
   - Status: "processing" (nur neues Event)
```

**Wichtig**: Nur PROCESSING Events vom `semantic_model_data_receptor` lösen einen Neustart aus. Events von anderen Services oder andere Event-Typen vom data_receptor führen nicht zur Cache-Löschung.

## Integration in andere Services

**Wichtig**: Erst nach Fertigstellung dieses Services implementieren!

### Pattern für Service-Integration

```python
from status_publisher import publish_status_event

# Start der Verarbeitung
publish_status_event(update_id, "PROCESSING", "service_name")

try:
    # ... Verarbeitung ...
    
    # Alle Nachrichten erfolgreich gesendet
    await queue1.send(msg1)
    await queue2.send(msg2)
    
    # COMPLETED erst nach allen Queue-Sends!
    publish_status_event(update_id, "COMPLETED", "service_name")
    
except Exception as e:
    publish_status_event(
        update_id, "ERROR", "service_name", 
        metadata={"error_details": str(e)}
    )
```

## Port-Übersicht

| Service | Port |
|---------|------|
| semantic-model-status-manager | **8007** |
| semantic-model-data-receptor | 8006 |
| score-csv-receptor | 8005 |
| score-analysis-project-tacxtac | 8004 |
| score-analysis-project | 8003 |
| foundational-semantic-model-generator | 8002 |
| semantic-model-generator | 8001 |
| semantic-model-aggregator | 8000 |

## Troubleshooting

### Service startet nicht

```bash
# Logs prüfen
docker-compose logs semantic-model-status-manager

# RabbitMQ Health prüfen
docker-compose exec rabbitmq rabbitmq-diagnostics ping
```

### Keine Events im Cache

1. Prüfe ob RabbitMQ Exchange existiert: `semantic_model.status`
2. Prüfe ob Queue gebunden ist: `status_manager_queue`
3. Prüfe ob andere Services Events publishen (noch nicht implementiert!)

### 404 bei Status-Abfrage

- Update_id nicht im Cache (max. 10 Einträge!)
- Service wurde neugestartet (In-Memory Cache)
- Update_id ist zu alt und wurde bereits entfernt (FIFO)

## Tech Stack

- **Python**: 3.11
- **FastAPI**: REST API Framework
- **aio-pika**: Async RabbitMQ Client
- **Pydantic**: Data Validation
- **Docker**: Containerization
- **Poetry**: Dependency Management

## Lizenz

Internes QualiTact Projekt
