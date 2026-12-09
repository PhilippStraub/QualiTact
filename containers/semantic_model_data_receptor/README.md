# Semantic Model Data Receptor

Microservice für den Empfang von Semantic Model Updates über eine REST API und deren Verteilung an drei Verarbeitungs-Queues.

## Überblick

Der **Semantic Model Data Receptor** ist ein FastAPI-basierter Microservice, der als Eintrittspunkt für Semantic Model Updates dient. Er empfängt vier Excel-Dateien über eine REST-Schnittstelle und verteilt diese an die entsprechenden RabbitMQ-Queues für die weitere Verarbeitung.

### Hauptfunktionen

- **REST API**: POST Endpoint `/model/update` für den Upload von 4 Excel-Dateien
- **Message Distribution**: Intelligente Verteilung der Dateien an 3 verschiedene Queues mit korrekten Headers
- **Health Monitoring**: Health-Check Endpoint zur Überwachung der RabbitMQ-Verbindung
- **Passive Queue Connection**: Verbindet sich passiv zu bereits existierenden Queues (keine Queue-Erstellung)

## API Endpoints

### POST /model/update

Empfängt ein Model Update mit 4 Excel-Dateien und verteilt diese an die Processing-Queues.

#### Request

- **Content-Type**: `multipart/form-data`
- **Form Fields**:
  - `update_id` (string, required): Eindeutige ID für dieses Update
  - `quality-attribute-classification-overview.xlsx` (file, required): QA Classification Excel
  - `tactic-classification-overview.xlsx` (file, required): Tactic Classification Excel
  - `data-quality-attributes.xlsx` (file, required): QA Data Excel
  - `data-tactics.xlsx` (file, required): Tactics Data Excel

#### Response

**Success (200 OK)**:
```json
{
  "status": "success",
  "update_id": "update-2024-01",
  "message": "Update update-2024-01 successfully dispatched to all processing queues",
  "queues_published": [
    "foundation_data_queue",
    "tacXtac_data_queue",
    "qaXtac_data_queue"
  ]
}
```

**Error Responses**:
- `400 Bad Request`: Fehlende oder ungültige Dateien/Parameter
- `500 Internal Server Error`: Fehler beim Dispatch zu Queues
- `503 Service Unavailable`: Dispatcher nicht bereit/nicht mit RabbitMQ verbunden

### GET /health

Health-Check Endpoint zur Statusüberwachung.

#### Response

**Healthy (200 OK)**:
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "dispatcher": "initialized",
  "output_queues": [
    "foundation_data_queue",
    "tacXtac_data_queue",
    "qaXtac_data_queue"
  ]
}
```

**Unhealthy (503 Service Unavailable)**:
```json
{
  "status": "unhealthy",
  "rabbitmq": "not_connected",
  "dispatcher": "initialized"
}
```

## Message Distribution

Die empfangenen Dateien werden wie folgt auf die Queues verteilt:

### 1. foundation_data_queue (update_part=1)
- **Files**: 
  - `qa_file`: quality-attribute-classification-overview.xlsx (Base64)
  - `tactics_file`: tactic-classification-overview.xlsx (Base64)
- **Consumer**: foundational-semantic-model-generator

### 2. tacXtac_data_queue (update_part=2)
- **Files**: 
  - `tactics_file`: data-tactics.xlsx (Base64)
- **Consumer**: score-analysis-project-tacxtac

### 3. qaXtac_data_queue (update_part=3)
- **Files**: 
  - `qa_file`: data-quality-attributes.xlsx (Base64)
  - `tactics_file`: data-tactics.xlsx (Base64)
- **Consumer**: score-analysis-project

## Message Format

Alle Nachrichten werden im folgenden Format gesendet:

**Headers**:
```
update-id: <update_id>
update-part: <1|2|3>
```

**Body** (JSON):
```json
{
  "qa_file": "<base64-encoded-excel>",
  "tactics_file": "<base64-encoded-excel>"
}
```

Die Dateien werden als Base64-encodierte Strings übertragen.

## Umgebungsvariablen

| Variable | Beschreibung | Default | Erforderlich |
|----------|--------------|---------|--------------|
| `RABBITMQ_URL` | RabbitMQ Connection URL | - | Ja |
| `FOUNDATION_DATA_QUEUE` | Name der Foundation Data Queue | `foundation_data_queue` | Nein |
| `TACXTAC_DATA_QUEUE` | Name der TacXtac Data Queue | `tacXtac_data_queue` | Nein |
| `QAXTAC_DATA_QUEUE` | Name der QaXTac Data Queue | `qaXtac_data_queue` | Nein |
| `LOG_LEVEL` | Logging Level | `INFO` | Nein |

## Docker Deployment

### Build

```bash
docker build -t semantic-model-data-receptor .
```

### Run

```bash
docker run -p 8006:8000 \
  -e RABBITMQ_URL="amqp://admin:admin@rabbitmq:5672/" \
  -e FOUNDATION_DATA_QUEUE="foundation_data_queue" \
  -e TACXTAC_DATA_QUEUE="tacXtac_data_queue" \
  -e QAXTAC_DATA_QUEUE="qaXtac_data_queue" \
  semantic-model-data-receptor
```

### Docker Compose

Der Service ist bereits in der `docker-compose.yaml` konfiguriert:

```bash
docker-compose up --build semantic-model-data-receptor
```

**Wichtig**: Der Service startet erst, nachdem alle Consumer-Services gestartet sind, da er sich passiv zu deren Queues verbindet:
- `foundational-semantic-model-generator` (erstellt foundation_data_queue)
- `score-analysis-project` (erstellt qaXtac_data_queue)
- `score-analysis-project-tacxtac` (erstellt tacXtac_data_queue)

## Lokale Entwicklung

### Installation

```bash
cd semantic_model_data_receptor
poetry install
```

### Start

```bash
poetry run python -m semantic_model_data_receptor.main
```

Der Service läuft auf `http://localhost:8000`.

### API Dokumentation

Nach dem Start ist die automatische API-Dokumentation verfügbar:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Testing

Ein PowerShell-Testskript ist verfügbar: `test_send_update.ps1`

### Vorbereitung

1. Erstellen Sie einen Ordner `test_files`:
   ```powershell
   mkdir test_files
   ```

2. Legen Sie die 4 Excel-Dateien dort ab:
   - `quality-attribute-classification-overview.xlsx`
   - `tactic-classification-overview.xlsx`
   - `data-quality-attributes.xlsx`
   - `data-tactics.xlsx`

### Ausführung

```powershell
.\test_send_update.ps1
```

Das Skript:
1. Prüft den Service-Health-Status
2. Validiert, dass alle 4 Dateien vorhanden sind
3. Sendet sie an `/model/update`
4. Zeigt die Response an

**Optionale Parameter**:
```powershell
# Eigene Update-ID
.\test_send_update.ps1 -UpdateId "update-2024-01"

# Anderer Dateien-Ordner
.\test_send_update.ps1 -FilesDir "C:\MeineDaten"

# Andere URL
.\test_send_update.ps1 -Url "http://localhost:8006/model/update"
```

## Architektur

### Komponenten

1. **main.py**: FastAPI Application & Startup
2. **api.py**: REST Endpoints (/model/update)
3. **dispatcher_service.py**: RabbitMQ Connection & Message Publishing
4. **health.py**: Health-Check Endpoint
5. **config.py**: Umgebungsvariablen & Konfiguration
6. **logger.py**: Logging Setup

### Abhängigkeiten

Der Service ist abhängig von:
- **RabbitMQ**: Muss healthy sein (service_healthy)
- **foundational-semantic-model-generator**: Muss gestartet sein (service_started)
- **score-analysis-project**: Muss gestartet sein (service_started)
- **score-analysis-project-tacxtac**: Muss gestartet sein (service_started)

### Datenfluss

```
User/UI
  ↓ (POST /model/update + 4 Excel files)
Semantic Model Data Receptor
  ↓ (validates & distributes)
  ├─→ foundation_data_queue (part 1) → foundational-semantic-model-generator
  ├─→ tacXtac_data_queue (part 2) → score-analysis-project-tacxtac
  └─→ qaXtac_data_queue (part 3) → score-analysis-project
```

## Fehlerbehandlung

Der Service implementiert atomare Operationen:
- Entweder werden **alle 3 Queues** erfolgreich beschickt
- Oder der gesamte Request wird mit einer Fehlermeldung abgelehnt

Bei Teilfehlern wird geloggt, welche Queues erfolgreich waren, bevor der Fehler auftrat.

## Monitoring

### Logs

Alle wichtigen Aktionen werden geloggt:
- RabbitMQ Connection Status
- Queue Connection Status
- File Upload Details (Anzahl, Größe)
- Message Publishing (Queue, update_id, update_part)
- Fehler mit vollständigen Tracebacks

### Health Status

Der `/health` Endpoint zeigt:
- Overall Service Status
- RabbitMQ Connection Status
- Dispatcher Initialization Status
- Liste der verbundenen Output-Queues

## Troubleshooting

### Dispatcher not connected to RabbitMQ

**Symptom**: 503 Service Unavailable

**Lösung**:
1. Prüfen ob RabbitMQ läuft: `docker-compose ps rabbitmq`
2. Logs prüfen: `docker-compose logs semantic-model-data-receptor`
3. Health-Check aufrufen: `curl http://localhost:8006/health`

### AMQP error connecting to output queue

**Symptom**: Service startet nicht, Fehler beim Queue-Connect

**Lösung**:
1. Sicherstellen, dass alle Consumer-Services laufen:
   ```bash
   docker-compose ps foundational-semantic-model-generator
   docker-compose ps score-analysis-project
   docker-compose ps score-analysis-project-tacxtac
   ```
2. Alle Services neu starten:
   ```bash
   docker-compose down
   docker-compose up --build
   ```

### File upload fails with 413 Payload Too Large

**Symptom**: Upload von großen Dateien schlägt fehl

**Lösung**: FastAPI hat ein Standard-Limit von 50MB. Für größere Dateien muss das Limit in der Webserver-Konfiguration erhöht werden.

## Lizenz

Dieses Projekt ist Teil des QualiTact-Systems.
