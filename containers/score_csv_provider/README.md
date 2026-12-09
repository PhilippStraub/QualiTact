# Score CSV Provider

Microservice für das Bereitstellen von CSV-Score-Dateien aus MongoDB GridFS über ein REST-Interface.

## Übersicht

Der **Score CSV Provider** ist ein FastAPI-basierter Microservice, der CSV-Dateien aus MongoDB GridFS abruft, die vom `score_csv_receptor` dort gespeichert wurden. Der Service bietet ein REST-API-Interface zur Abfrage der aktuellen CSV-Dateien und der Versionsinformation.

## Funktionalität

- **CSV-Dateien abrufen**: Liefert alle CSV-Dateien (qaXtac und tacXtac) der aktuellen Version
- **Versionsinformation**: Liefert die aktuelle `update_id` der gespeicherten CSV-Dateien
- **Health-Check**: Überwacht die MongoDB-Verbindung
- **Base64-Encoding**: CSV-Inhalte werden Base64-encoded für sichere JSON-Übertragung

## API-Endpoints

### 1. GET `/model/csv`

Liefert alle CSV-Dateien der aktuellen Version aus MongoDB GridFS.

**Response:**
```json
{
  "model": "QualiTact",
  "update_id": "12345",
  "files": [
    {
      "filename": "qaXtac_scores_12345.csv",
      "content": "dGFjdGljLHFhLHNjb3JlClQxLFExLDAuODU="  // Base64-encoded
    },
    {
      "filename": "tacXtac_scores_12345.csv",
      "content": "dGFjdGljMSx0YWN0aWMyLHNjb3JlClQxLFQyLDAuNzI="  // Base64-encoded
    }
  ]
}
```

**Status Codes:**
- `200 OK`: CSV-Dateien erfolgreich abgerufen
- `404 NOT FOUND`: Keine CSV-Dateien in der Datenbank gefunden
- `503 SERVICE UNAVAILABLE`: MongoDB-Verbindung nicht verfügbar

### 2. GET `/model/csv/version`

Liefert die aktuelle Version (update_id) der gespeicherten CSV-Dateien.

**Response:**
```json
{
  "model": "QualiTact",
  "update_id": "12345"
}
```

**Status Codes:**
- `200 OK`: Version erfolgreich abgerufen
- `404 NOT FOUND`: Keine Versionsinformation gefunden
- `503 SERVICE UNAVAILABLE`: MongoDB-Verbindung nicht verfügbar

### 3. GET `/health`

Health-Check Endpoint zur Überwachung des Service-Status.

**Response:**
```json
{
  "status": "ok",
  "mongodb": "connected"
}
```

**Status Codes:**
- `200 OK`: Service ist healthy
- `503 SERVICE UNAVAILABLE`: Service ist unhealthy

## Umgebungsvariablen

| Variable | Beschreibung | Default | Erforderlich |
|----------|-------------|---------|--------------|
| `MONGODB_URL` | MongoDB-Verbindungs-URL | - | ✅ |
| `MONGODB_DATABASE` | MongoDB-Datenbankname | `qualitact` | ❌ |
| `LOG_LEVEL` | Logging-Level (DEBUG, INFO, WARNING, ERROR) | `INFO` | ❌ |

## Docker-Konfiguration

### docker-compose.yaml

```yaml
score-csv-provider:
  build:
    context: ./score_csv_provider
    dockerfile: Dockerfile
  container_name: score-csv-provider
  environment:
    MONGODB_URL: "mongodb://admin:admin@mongodb:27017/"
    MONGODB_DATABASE: "qualitact"
    LOG_LEVEL: "INFO"
  ports:
    - "8008:8000"
  depends_on:
    mongodb:
      condition: service_healthy
  restart: unless-stopped
  volumes:
    - ./score_csv_provider/src:/app/src
```

## Abhängigkeiten

- **MongoDB**: Der Service benötigt eine funktionierende MongoDB-Instanz
- **score_csv_receptor**: CSV-Dateien werden vom `score_csv_receptor` in GridFS gespeichert

## Build & Deployment

### Lokaler Build

```bash
cd score_csv_provider
poetry install
poetry run python -m score_csv_provider.main
```

### Docker Build

```bash
docker-compose build score-csv-provider
```

### Container starten

```bash
docker-compose up -d score-csv-provider
```

## API-Testing

### cURL Beispiele

**CSV-Dateien abrufen:**
```bash
curl -X GET http://localhost:8008/model/csv
```

**Version abrufen:**
```bash
curl -X GET http://localhost:8008/model/csv/version
```

**Health-Check:**
```bash
curl -X GET http://localhost:8008/health
```

### PowerShell Beispiele

**CSV-Dateien abrufen:**
```powershell
Invoke-RestMethod -Uri "http://localhost:8008/model/csv" -Method Get
```

**Base64-Decoding in PowerShell:**
```powershell
$response = Invoke-RestMethod -Uri "http://localhost:8008/model/csv" -Method Get
foreach ($file in $response.files) {
    $csvContent = [System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String($file.content))
    Write-Host "=== $($file.filename) ==="
    Write-Host $csvContent
}
```

## Datenmodell

### GridFS Metadaten

Der Service liest CSV-Dateien aus GridFS, die folgende Metadaten haben:

```json
{
  "metadata": {
    "collection_id": "qualitact_scores",
    "update_id": "12345",
    "update_part": 2,  // oder 3
    "timestamp": "2026-02-12T10:30:00"
  }
}
```

- **collection_id**: Fester Identifier `"qualitact_scores"`
- **update_id**: Versions-ID der CSV-Dateien
- **update_part**: Teil der Update-Sequenz (2 = tacXtac, 3 = qaXtac)

## Logging

Der Service verwendet strukturiertes Logging mit konfigurierbaren Log-Levels:

```
2026-02-12 10:30:00 - score_csv_provider.main - INFO - Starting Score CSV Provider Service...
2026-02-12 10:30:01 - score_csv_provider.mongodb_client - INFO - Successfully connected to MongoDB
2026-02-12 10:30:05 - score_csv_provider.api_routes - INFO - Successfully retrieved 2 CSV file(s) for update_id: 12345
```

## Architektur

```
┌─────────────────────┐
│  Frontend / Client  │
└─────────┬───────────┘
          │ HTTP GET
          ▼
┌─────────────────────┐
│ score_csv_provider  │
│   (FastAPI)         │
│                     │
│  - REST API         │
│  - Base64 Encoding  │
└─────────┬───────────┘
          │ GridFS Read
          ▼
┌─────────────────────┐
│   MongoDB GridFS    │
│                     │
│  (CSV Storage)      │
└─────────────────────┘
```

## Fehlerbehandlung

- **MongoDB Verbindungsfehler**: Service startet trotzdem, gibt aber 503-Fehler bei API-Aufrufen
- **Keine CSV-Dateien**: 404-Fehler mit entsprechender Fehlermeldung
- **Datenbankfehler**: 500-Fehler mit Fehlerdetails im Log

## Entwicklung

### Live-Reload

Durch das Volume-Mapping in docker-compose werden Code-Änderungen automatisch übernommen:

```yaml
volumes:
  - ./score_csv_provider/src:/app/src
```

### Logs anzeigen

```bash
docker logs -f score-csv-provider
```

## Version

**0.1.0** - Initiale Version mit CSV-Datei-Bereitstellung via REST-API

## Lizenz

Internes Projekt - QualiTact
