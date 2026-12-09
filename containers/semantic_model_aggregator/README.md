# Semantic Model Aggregator

Robust aggregator service for RabbitMQ message processing and Fuseki integration.

## Übersicht

Der Semantic Model Aggregator empfängt TTL-Daten aus 3 verschiedenen RabbitMQ-Queues, aggregiert diese und schreibt sie in eine Fuseki-Datenbank. Er implementiert die robusten Message-Validation- und Buffering-Mechanismen aus `score_csv_receptor`.

## Features

### ✅ Robuste Message-Verarbeitung

- **Multi-Update-Buffer**: Gleichzeitige Verarbeitung mehrerer `update_id`s (konfigurierbar via `MAX_BUFFER_SIZE`)
- **Queue-Type-Duplikat-Erkennung**: Verhindert doppelte Messages vom selben Queue-Type
- **Atomares ACK**: Alle 3 Parts werden zusammen ACKed oder alle requeued
- **Timeout-Mechanismus**: Background-Task räumt unvollständige Messages nach `BUFFER_TIMEOUT` auf
- **Retry mit Exponential Backoff**: Automatische Wiederholung bei temporären Fehlern (3 Retries mit 5s, 10s, 20s Delays)
- **Dead Letter Queue**: Kritische Fehler landen automatisch in DLQ für manuelle Inspektion

### 📊 Status-Events

- `PROCESSING`: Erste Part-Nachricht empfangen
- `COMPLETED`: Alle Parts erfolgreich aggregiert und in Fuseki gespeichert
- `ERROR`: Bei DLQ-Verwerfung (Timeout, Buffer-Overflow, Max Retries, Invalide Daten)

## Architektur

### Buffer-Struktur

```python
buffer = {
    "update_id_1": {
        "parts": {
            1: {"ttl": "...", "message": aio_pika.IncomingMessage, "queue_name": "foundation_model_queue"},
            2: {"ttl": "...", "message": ..., "queue_name": "qaXtac_model_queue"},
            3: {"ttl": "...", "message": ..., "queue_name": "tacXtac_model_queue"}
        },
        "arrival_time": float,
        "queue_types_seen": {"foundation_model_queue", "qaXtac_model_queue", "tacXtac_model_queue"}
    }
}
```

### Queue-zu-Part-Mapping

| Queue | Expected Part |
|-------|---------------|
| `foundation_model_queue` | 1 |
| `qaXtac_model_queue` | 2 |
| `tacXtac_model_queue` | 3 |

## Konfiguration

### Umgebungsvariablen

```bash
# RabbitMQ & Fuseki
RABBITMQ_URL=amqp://admin:admin@rabbitmq:5672/
FUSEKI_ENDPOINT=http://localhost:3030/qualitact/data
QUEUE_NAMES=qaXtac_model_queue,tacXtac_model_queue,foundation_model_queue

# Buffer Configuration
MAX_BUFFER_SIZE=5           # Max parallele update_ids (Default: 5)
BUFFER_TIMEOUT=300          # Timeout in Sekunden (Default: 300 = 5min)
BUFFER_CLEANUP_INTERVAL=30  # Cleanup-Intervall in Sekunden (Default: 30)

# Retry Configuration  
MAX_RETRIES=3               # Max Retry-Versuche (Default: 3)
RETRY_DELAY_BASE=5          # Basis-Delay in Sekunden (Default: 5)
                            # Retry 1: 5s, Retry 2: 10s, Retry 3: 20s

# Logging
LOG_LEVEL=INFO              # DEBUG, INFO, WARNING, ERROR
```

### Konfigurationsprofile

#### Standard (Konservativ, empfohlen)
```bash
MAX_BUFFER_SIZE=5
BUFFER_TIMEOUT=300
BUFFER_CLEANUP_INTERVAL=30
MAX_RETRIES=3
RETRY_DELAY_BASE=5
```

#### Hoher Durchsatz
```bash
MAX_BUFFER_SIZE=10
BUFFER_TIMEOUT=600
BUFFER_CLEANUP_INTERVAL=60
MAX_RETRIES=5
RETRY_DELAY_BASE=10
```

#### Niedrige Latenz (aggressiv)
```bash
MAX_BUFFER_SIZE=3
BUFFER_TIMEOUT=120
BUFFER_CLEANUP_INTERVAL=15
MAX_RETRIES=2
RETRY_DELAY_BASE=3
```

## Fehlerbehandlung

### ✅ ACK (Erfolgreiche Verarbeitung)

Bedingungen (ALLE müssen erfüllt sein):
1. Alle 3 Parts im Buffer vorhanden
2. TTL-Daten erfolgreich in Fuseki gespeichert
3. COMPLETED-Event erfolgreich publiziert

**Verhalten:** Alle 3 Messages werden atomar ACKed → permanent aus RabbitMQ entfernt

### ♻️ NACK mit Requeue (Temporärer Fehler)

Bedingungen:
- Fuseki nicht erreichbar
- Netzwerk-Timeout
- Temporäre Speicherfehler

**Verhalten:**
- Exponentieller Backoff: Retry 1 (5s) → Retry 2 (10s) → Retry 3 (20s)
- Nach 3 Retries → DLQ

### ❌ NACK ohne Requeue → DLQ (Kritischer Fehler)

| Fehlertyp | Beispiel |
|-----------|----------|
| Invalide Headers | `update-id` oder `update-part` fehlt |
| Type-Mismatch | `update-part` ist kein Integer |
| Wrong Queue-Part | Part 2 von `foundation_model_queue` (erwartet Part 1) |
| Queue-Type-Duplikat | 2x Part 1 von `foundation_model_queue` |
| Buffer-Overflow | 6. update_id bei MAX_BUFFER_SIZE=5 |
| Timeout | Unvollständig nach 300s |
| Max Retries Exceeded | 3 Requeue-Versuche fehlgeschlagen |
| Body-Dekodierungs-Fehler | Korrupte TTL-Daten |

**Verhalten:** Nachricht → DLQ für manuelle Inspektion

## RabbitMQ-Konfiguration

### QoS-Settings

```python
await channel.set_qos(prefetch_count=1)
```

**Effekt:**
- Nur 1 unacknowledged Message gleichzeitig pro Consumer
- Verhindert Buffer-Überflutung
- Fairere Lastverteilung

### Dead Letter Exchange Setup

```python
# Dead Letter Exchange
DEAD_LETTER_EXCHANGE = "aggregator_dlx"

# Dead Letter Queues (automatisch generiert)
DEAD_LETTER_QUEUES = [
    "qaXtac_model_queue_dlq",
    "tacXtac_model_queue_dlq",
    "foundation_model_queue_dlq"
]
```

## API

### Health Check

```bash
GET /health
```

**Response:**
```json
{
    "status": "healthy",
    "service": "semantic_model_aggregator",
    "rabbitmq_connected": true,
    "buffer_size": 2,
    "max_buffer_size": 5
}
```

## Monitoring

### Empfohlene Metriken

- **Buffer-Größe**: Aktuelle Anzahl gebufferter update_ids
- **Timeout-Rate**: Anzahl Timeouts pro Stunde  
- **DLQ-Verwerfungen**: Nach Typ gruppiert
- **ERROR-Events**: Alle DLQ-Verwerfungen
- **Retry-Statistiken**: Durchschnittliche Retries pro ACK
- **ACK/NACK-Ratio**: Erfolgsquote
- **Verarbeitungszeit**: Von erstem Part bis ACK

## Entwicklung

### Installation

```bash
poetry install
```

### Lokaler Start

```bash
poetry run python -m semantic_model_aggregator.main
```

### Docker Build

```bash
docker build -t semantic_model_aggregator .
```

## Best Practices

### ✅ DO

1. Immer atomar ACKen (alle 3 Parts zusammen)
2. Erst persistieren, dann ACKen
3. Strukturiertes Logging mit `update_id`, `part`, `queue_name`, `retry_count`
4. ERROR-Events bei allen DLQ-Verwerfungen publizieren
5. Retry-Counts persistent tracken

### ❌ DON'T

1. Nicht einzeln ACKen (inkonsistente States)
2. Nicht vor Persistierung ACKen (Datenverlust)
3. Nicht endlos requeuen (MAX_RETRIES nutzen)
4. Nicht ohne Delay requeuen (Exponentieller Backoff)
5. Nicht ohne Timeout buffern (Memory-Leaks)

## Implementierungsdetails

Basiert auf `score_csv_receptor` Reference Implementation. Siehe [message_validation_mechanism.md](../../message_validation_mechanism.md) für vollständige Dokumentation.
