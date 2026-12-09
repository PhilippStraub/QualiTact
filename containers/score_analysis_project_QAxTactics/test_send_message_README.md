# Test Send Message

Dieses PowerShell-Skript testet den Score Analysis Service, indem es eine Test-Nachricht an die RabbitMQ-Queue `qaXtac_data_queue` sendet.

## Voraussetzungen

1. **Docker-Services laufen:**
   ```powershell
   docker-compose up -d rabbitmq semantic-model-generator score-analysis-project
   ```

2. **Test-Daten vorhanden:**
   - `src/score_analysis_project/data/SMS/data-tactics.xlsx`
   - `src/score_analysis_project/data/SMS/data-quality-attributes.xlsx`

## Test ausführen

```powershell
.\test_send_message.ps1
```

## Was passiert?

1. Das Skript liest die Excel-Dateien aus dem `data/SMS` Ordner
2. Kodiert sie als Base64
3. Erstellt eine JSON-Nachricht mit den Dateien
4. Sendet die Nachricht an RabbitMQ mit folgenden Headern:
   - `update-id`: "test-score-001"
   - `update-part`: "3" (wichtig: Score Analyzer erwartet update-part = 3)

## Erwartetes Ergebnis

Der Score Analysis Service sollte:
1. Die Nachricht aus `qaXtac_data_queue` konsumieren
2. Die Excel-Dateien dekodieren
3. Score-Analyse durchführen
4. **JSON-Output** in `qaXtac_score_queue` veröffentlichen
5. **CSV-Output** in `qaXtac_score_csv_queue` veröffentlichen

## Logs überprüfen

```powershell
# Service-Logs ansehen
docker logs score-analysis-project -f

# Health-Check
curl http://localhost:8003/health

# RabbitMQ Management UI
# http://localhost:15672 (admin/admin)
```

## Ausgabe-Queues überprüfen

Im RabbitMQ Management UI (http://localhost:15672):
- Queue: `qaXtac_score_queue` sollte 1 Nachricht enthalten (JSON)
- Queue: `qaXtac_score_csv_queue` sollte 1 Nachricht enthalten (CSV)

## Troubleshooting

### Fehler: "Datei nicht gefunden"
Stelle sicher, dass die Excel-Dateien im `data/SMS` Ordner vorhanden sind.

### Fehler: "Nachricht konnte nicht geroutet werden"
- Stelle sicher, dass RabbitMQ läuft: `docker-compose ps rabbitmq`
- Stelle sicher, dass der Service läuft: `docker-compose ps score-analysis-project`

### Fehler: "Output queue not found"
Der Service benötigt **semantic-model-generator**, um die Output-Queues zu erstellen:
```powershell
docker-compose up -d semantic-model-generator
```

## Ungültige Nachrichten testen

### Test: Falscher update-part (sollte in DLQ landen)
```powershell
# update-part auf 1 oder 2 setzen (erwartet wird 3)
# Editiere test_send_message.ps1, Zeile mit update-part
```

Die Nachricht sollte in der Dead Letter Queue `qaXtac_data_dlq` landen.
