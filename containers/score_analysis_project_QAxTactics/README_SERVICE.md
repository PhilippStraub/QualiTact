# Score Analysis Project (QA x Tactics)

Microservice zur Analyse von Quality Attribute (QA) und Tactic Beziehungen. Der Service berechnet statistische Scores basierend auf Excel-Eingabedaten und veröffentlicht die Ergebnisse über RabbitMQ-Queues.

## Architektur

### Input
- **Queue**: `qaXtac_data_queue`
- **Message Format**: JSON mit Base64-kodierten Excel-Dateien
  ```json
  {
    "qa_file": "base64_encoded_excel",
    "tactics_file": "base64_encoded_excel"
  }
  ```
- **Message Headers**:
  - `update-id`: String (z.B. "update-001")
  - `update-part`: Integer (muss 3 sein)

### Output
- **JSON Queue**: `qaXtac_score_queue` - Enthält berechnete Scores als JSON
- **CSV Queue**: `qaXtac_score_csv_queue` - Enthält detaillierte Scores als CSV

### Dead Letter Queue
- **DLQ**: `qaXtac_data_dlq` - Für ungültige Nachrichten (z.B. falscher update-part)

## Abhängigkeiten

Der Service **muss nach** `semantic-model-generator` starten, da dieser die Queue `qaXtac_score_queue` erstellt (die wir als Output nutzen).

```yaml
depends_on:
  rabbitmq:
    condition: service_healthy
  semantic-model-generator:
    condition: service_started  # Erstellt qaXtac_score_queue
```

## Queue-Verwaltung

### Queues die dieser Service ERSTELLT:
- `qaXtac_data_queue` (Input Queue + DLX)
- `qaXtac_data_dlq` (Dead Letter Queue)
- `qaXtac_score_csv_queue` (Output Queue für zukünftigen CSV-Service)

### Queues zu denen dieser Service PASSIV verbindet:
- `qaXtac_score_queue` (Output Queue, erstellt von semantic-model-generator)

## Konfiguration (Environment Variables)

### RabbitMQ
- `RABBITMQ_URL` (required): z.B. "amqp://admin:admin@rabbitmq:5672/"

### Queues
- `QAXTAC_DATA_QUEUE` (default: "qaXtac_data_queue")
- `QAXTAC_SCORE_QUEUE` (default: "qaXtac_score_queue")
- `QAXTAC_SCORE_CSV_QUEUE` (default: "qaXtac_score_csv_queue")
- `QAXTAC_DATA_DLQ` (default: "qaXtac_data_dlq")

### Analysis Parameters
- `MIN_SUPPORT_TACTIC` (default: "1") - Minimale Anzahl Taktiken für Analyse
- `MIN_SUPPORT_QA` (default: "1") - Minimale Anzahl QAs für Analyse
- `USE_PSEUDOCOUNT` (default: "False") - Pseudocount aktivieren
- `PSEUDOCOUNT` (default: "0.5") - Pseudocount Wert
- `TANH_ALPHA` (default: "0.5") - Skalierungsfaktor für logRR Normalisierung
- `CONFIDENCE_K` (default: "15") - Regulierungsfaktor für Confidence-Berechnung
- `DEFAULT_WEIGHT_LOGRR` (default: "0.5") - Gewichtung logRR
- `DEFAULT_WEIGHT_PHI` (default: "0.5") - Gewichtung Phi

### Logging
- `LOG_LEVEL` (default: "INFO")

## Docker Build & Run

### Mit docker-compose (empfohlen)

```powershell
# Alle Services starten
docker-compose up -d

# Nur diesen Service neu bauen und starten
docker-compose up -d --build score-analysis-project

# Logs ansehen
docker logs score-analysis-project -f
```

### Standalone Build

```powershell
cd score_analysis_project_QAxTactics
docker build -t score-analysis-project .
```

## Entwicklung

### Lokale Installation

```powershell
poetry install
```

### Service lokal starten

```powershell
# Umgebungsvariablen setzen
$env:RABBITMQ_URL = "amqp://admin:admin@localhost:5672/"

# Service starten
poetry run python -m score_analysis_project.main
```

### Tests ausführen

Siehe [test_send_message_README.md](test_send_message_README.md)

```powershell
.\test_send_message.ps1
```

## Health Check

```powershell
curl http://localhost:8003/health
```

**Erfolgreiche Response (200 OK):**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "analyzer": "initialized",
  "input_queues": ["qaXtac_data_queue"],
  "output_queues": ["qaXtac_score_queue", "qaXtac_score_csv_queue"],
  "dead_letter_queues": ["qaXtac_data_dlq"]
}
```

**Unhealthy Response (503 Service Unavailable):**
```json
{
  "status": "unhealthy",
  "rabbitmq": "not_connected",
  "analyzer": "initialized"
}
```

## Score-Berechnung

Der Service verwendet folgende statistische Metriken:

1. **Contingency Table**: a, b, c, d Werte für QA-Tactic Paare
2. **Risk Ratio (RR)**: Relatives Risiko
3. **Log Risk Ratio**: Logarithmiertes RR
4. **Phi Coefficient**: Korrelationskoeffizient
5. **Fisher's Exact Test**: p-value
6. **Confidence**: Basierend auf geometric mean von Support-Werten

### Final Score Formel

```
Score = w_p * (w_logRR * logRR_norm + w_phi * phi_norm) * confidence
```

Wobei:
- `w_p`: p-value weight = min(1.0, -log10(p)/3.0)
- `logRR_norm`: tanh(TANH_ALPHA * logRR)
- `phi_norm`: phi (unverändert)
- `confidence`: 1 - exp(-sqrt(T*Q) / CONFIDENCE_K)

## Integration mit anderen Services

```
┌─────────────────┐
│  Data Source    │
└────────┬────────┘
         │ Excel Files (Base64)
         v
┌─────────────────────────┐
│ qaXtac_data_queue       │
└────────┬────────────────┘
         │ update-part = 3
         v
┌──────────────────────────┐
│ score-analysis-project   │ <-- Dieser Service
│ (Port 8003)              │
└────┬──────────────┬──────┘
     │              │
     v              v
┌─────────────┐  ┌───────────────────┐
│ qaXtac_     │  │ qaXtac_score_     │
│ score_queue │  │ csv_queue         │
└─────┬───────┘  └─────┬─────────────┘
      │                │
      v                v
┌──────────────┐  ┌──────────────┐
│ semantic_    │  │ CSV Storage  │
│ model_       │  │ Service      │
│ generator    │  │ (future)     │
└──────────────┘  └──────────────┘
```

## Troubleshooting

### Service startet nicht
- Prüfe ob RabbitMQ healthy ist: `docker-compose ps rabbitmq`
- Prüfe ob semantic-model-generator läuft: `docker-compose ps semantic-model-generator`

### Output-Queues nicht gefunden
- Stelle sicher, dass semantic-model-generator **vor** diesem Service gestartet wurde
- Queues werden im passiven Modus verbunden (müssen bereits existieren)

### Nachrichten landen in DLQ
- Prüfe `update-part` Header (muss 3 sein)
- Prüfe `update-id` Header (muss vorhanden sein)
- Validiere Excel-Dateien Format

### Logs einsehen

```powershell
# Container Logs
docker logs score-analysis-project -f

# RabbitMQ Logs
docker logs rabbitmq -f
```

## Lizenz

Siehe Projekt-Root für Lizenz-Informationen.
