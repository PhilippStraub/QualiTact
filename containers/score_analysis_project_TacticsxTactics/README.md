# Score Analysis Project - TacticsxTactics

Microservice zur Analyse von **Tactic×Tactic** Beziehungen und Berechnung von Scores.

## Übersicht

Dieser Service analysiert Beziehungen zwischen Taktiken (Tactics) und berechnet Scores für alle möglichen Tactic-Paare (außer Tactic mit sich selbst). Er ist Teil einer Microservice-Architektur und kommuniziert über RabbitMQ-Queues.

## Architektur

```
RabbitMQ Queue (tacXtac_data_queue)
    ↓
Score Analysis Service (TacticsxTactics)
    ↓
Output Queues:
  - tacXtac_score_queue (JSON) → semantic-model-generator
  - tacXtac_score_csv_queue (CSV) → future service
```

## Features

- ✅ RabbitMQ-basierte Kommunikation mit Dead Letter Queue Support
- ✅ Automatische Queue-Deklaration und Verbindung
- ✅ Message-Validierung (update-id, update-part = 2)
- ✅ Excel-Datei Processing (Base64-encoded)
- ✅ Statistische Analyse (Fisher's Exact Test, logRR, Phi-Koeffizient)
- ✅ Health-Check Endpoint
- ✅ Docker-basiertes Deployment
- ✅ Environment-basierte Konfiguration

## Technologie-Stack

- **Python 3.11**
- **FastAPI** - Async Web Framework
- **aio-pika** - Async RabbitMQ Client
- **pandas** - Data Processing
- **scipy** - Statistical Analysis
- **Docker** - Containerization

## Message Format

### Input Message (tacXtac_data_queue)

**Headers:**
```
update-id: string (required)
update-part: 2 (required, muss 2 sein!)
```

**Body (JSON):**
```json
{
  "tactics_file": "<base64-encoded-xlsx>"
}
```

### Output Message (tacXtac_score_queue)

**Headers:**
```
update-id: string (from input)
update-part: 2 (from input)
content-type: application/json
```

**Body (JSON):**
```json
{
  "Scores": [
    {
      "Tactic1": "TacticName1",
      "Tactic1_Sum": 42,
      "Tactic2": "TacticName2",
      "Tactic2_Sum": 35,
      "Score": 0.8567,
      "Score_minus_conf": 0.9123,
      "Confidence": 0.9387
    }
  ]
}
```

### Output Message (tacXtac_score_csv_queue)

**Headers:**
```
update-id: string (from input)
update-part: 2 (from input)
content-type: text/csv
```

**Body (CSV):**
```csv
Tactic_A,Tactic_B,a,b,c,d,n,n_series_1,n_series_2,confidence,logRR,phi,p_value,logRR_norm,phi_norm,Score_default,Score_minus_conf
...
```

## Environment Variables

```env
# RabbitMQ Connection (required)
RABBITMQ_URL=amqp://admin:admin@rabbitmq:5672/

# Queue Names (optional, defaults shown)
TACXTAC_DATA_QUEUE=tacXtac_data_queue
TACXTAC_SCORE_QUEUE=tacXtac_score_queue
TACXTAC_SCORE_CSV_QUEUE=tacXtac_score_csv_queue
TACXTAC_DATA_DLQ=tacXtac_data_dlq

# Analysis Parameters (optional)
MIN_SUPPORT_TACTIC=1
USE_PSEUDOCOUNT=False
PSEUDOCOUNT=0.5
TANH_ALPHA=0.5
CONFIDENCE_K=15
DEFAULT_WEIGHT_LOGRR=0.5
DEFAULT_WEIGHT_PHI=0.5

# Logging (optional)
LOG_LEVEL=INFO
```

## Queue Configuration

| Queue Name | Type | Created By | Purpose |
|------------|------|------------|---------|
| `tacXtac_data_queue` | Input | This Service | Receives Excel data |
| `tacXtac_score_queue` | Output | semantic-model-generator | JSON scores for model generation |
| `tacXtac_score_csv_queue` | Output | This Service | CSV scores for future processing |
| `tacXtac_data_dlq` | DLQ | This Service | Invalid messages |

## Message Validation

Messages werden in die DLQ verschoben wenn:
- ❌ Header `update-id` fehlt
- ❌ Header `update-part` fehlt
- ❌ `update-part` ist nicht `2`
- ❌ Body ist kein valides JSON
- ❌ Feld `tactics_file` fehlt
- ❌ Base64-Dekodierung fehlschlägt
- ❌ Excel-Datei ist ungültig

## Docker Deployment

### Mit docker-compose starten

```bash
# Komplettes System starten
docker-compose up -d

# Nur dieser Service
docker-compose up -d score-analysis-project-tacxtac

# Logs ansehen
docker logs score-analysis-project-tacxtac -f

# Service neu bauen
docker-compose up -d --build score-analysis-project-tacxtac
```

### Dependencies

Der Service benötigt:
1. **RabbitMQ** (healthy) - Message Broker
2. **semantic-model-generator** (started) - Erstellt die Output-Queue `tacXtac_score_queue`

## Health Check

```bash
curl http://localhost:8004/health
```

**Healthy Response (200):**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "analyzer": "initialized",
  "input_queues": ["tacXtac_data_queue"],
  "output_queues": ["tacXtac_score_queue", "tacXtac_score_csv_queue"],
  "dead_letter_queues": ["tacXtac_data_dlq"]
}
```

**Unhealthy Response (503):**
```json
{
  "status": "unhealthy",
  "rabbitmq": "not_connected",
  "analyzer": "initialized"
}
```

## Testing

### Test-Nachricht senden

```powershell
.\test_send_message.ps1
```

Das Skript:
1. Liest `data/SMS/data-tactics.xlsx`
2. Kodiert als Base64
3. Sendet an `tacXtac_data_queue`
4. Mit `update-part: 2`

Detaillierte Anleitung: [test_send_message_README.md](test_send_message_README.md)

## Lokale Entwicklung

### Setup

```bash
# Poetry installieren
pip install poetry

# Dependencies installieren
poetry install

# Service starten (development mode)
poetry run python -m score_analysis_project.main
```

### Hot Reload

Im docker-compose.yaml ist bereits ein Volume-Mount konfiguriert:
```yaml
volumes:
  - ./score_analysis_project_TacticsxTactics/src:/app/src
```

Code-Änderungen werden automatisch erkannt (uvicorn reload=True).

## Unterschiede zu QAxTactics Service

| Eigenschaft | QAxTactics | TacticsxTactics |
|-------------|------------|-----------------|
| **Analyse** | QA × Tactic Paare | Tactic × Tactic Paare |
| **Input Dateien** | 2 (QA + Tactics) | 1 (Tactics) |
| **update-part** | 3 | 2 |
| **Input Queue** | qaXtac_data_queue | tacXtac_data_queue |
| **Output Queue** | qaXtac_score_queue | tacXtac_score_queue |
| **Port** | 8003 | 8004 |
| **Selbstvergleich** | - | Ausgeschlossen (Tactic ≠ Tactic) |

## Algorithmus

### Score-Berechnung

Für jedes Tactic-Paar (Tactic1 ≠ Tactic2):

1. **Kontingenz-Tabelle erstellen:**
   ```
         Tactic2=1  Tactic2=0
   Tactic1=1    a         c
   Tactic1=0    b         d
   ```

2. **Metriken berechnen:**
   - logRR (Log Risk Ratio)
   - Phi-Koeffizient
   - Fisher's Exact Test (p-value)
   - Confidence Score

3. **Normalisierung:**
   - logRR_norm = tanh(α × logRR)
   - phi_norm = phi

4. **Gewichteter Score:**
   ```
   base_score = w_logRR × logRR_norm + w_phi × phi_norm
   w_p = min(1.0, -log10(p_value)/3)
   Score = w_p × base_score × confidence
   ```

### Filter-Kriterien

- MIN_SUPPORT_TACTIC: Minimale Unterstützung pro Tactic (default: 1)
- Spalten mit Summe < 1 werden entfernt

## Monitoring

### RabbitMQ Management UI

http://localhost:15672 (admin/admin)

Überwache:
- Queue Längen
- Message Rates
- DLQ Messages

### Service Logs

```bash
docker logs score-analysis-project-tacxtac -f
```

Key Log Messages:
- `Starting Score Analyzer Service (TacticsxTactics)...`
- `All queues successfully declared/connected`
- `Successfully analyzed scores for update-id: xxx`
- `Published JSON/CSV scores to queue`

## Troubleshooting

### Service startet nicht

```bash
# Prüfe RabbitMQ Status
docker-compose ps rabbitmq

# Prüfe semantic-model-generator
docker-compose ps semantic-model-generator

# Prüfe Service Logs
docker logs score-analysis-project-tacxtac
```

### "Output queue not found"

Der Service benötigt semantic-model-generator:
```bash
docker-compose up -d semantic-model-generator
```

### Nachrichten landen in DLQ

Prüfe:
1. `update-part` ist `2`
2. `update-id` Header vorhanden
3. `tactics_file` im Body vorhanden
4. Excel-Datei ist valide

### Excel Processing Fehler

Logs prüfen:
```bash
docker logs score-analysis-project-tacxtac -f | grep ERROR
```

Häufige Probleme:
- Excel-Datei ist korrupt
- Excel-Datei hat falsches Format
- Keine numerischen Daten

## Integration

### Upstream Service

Ein zukünftiger Service muss Nachrichten an `tacXtac_data_queue` senden mit:
- Excel-Datei (Base64-encoded)
- Header: `update-id`, `update-part: 2`

### Downstream Service

**semantic-model-generator** konsumiert `tacXtac_score_queue` und:
- Generiert RDF/Turtle Semantic Models
- Speichert in `tacXtac_model_queue`

Ein zukünftiger Service kann `tacXtac_score_csv_queue` konsumieren.

## License

Internal Project - QualiTact
