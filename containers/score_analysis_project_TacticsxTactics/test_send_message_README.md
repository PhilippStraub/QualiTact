# Test Send Message - TacticsxTactics

Dieses PowerShell-Skript testet den Score Analysis Service (TacticsxTactics), indem es eine Test-Nachricht an die RabbitMQ-Queue `tacXtac_data_queue` sendet.

## Voraussetzungen

1. **Docker-Services laufen:**
   ```powershell
   docker-compose up -d rabbitmq semantic-model-generator score-analysis-project-tacxtac
   ```

2. **Test-Daten vorhanden:**
   - `src/score_analysis_project/data/SMS/data-tactics.xlsx`

## Test ausführen

```powershell
.\test_send_message.ps1
```

## Was passiert?

1. Das Skript liest die Excel-Datei aus dem `data/SMS` Ordner
2. Kodiert sie als Base64
3. Erstellt eine JSON-Nachricht mit der Datei
4. Sendet die Nachricht an RabbitMQ mit folgenden Headern:
   - `update-id`: "test-tacxtac-001"
   - `update-part`: "2" (wichtig: TacticsxTactics Score Analyzer erwartet update-part = 2)

## Erwartetes Ergebnis

Der Score Analysis Service sollte:
1. Die Nachricht aus `tacXtac_data_queue` konsumieren
2. Die Excel-Datei dekodieren
3. Tactic×Tactic Score-Analyse durchführen (alle Tactic-Paare außer Tactic mit sich selbst)
4. **JSON-Output** in `tacXtac_score_queue` veröffentlichen
5. **CSV-Output** in `tacXtac_score_csv_queue` veröffentlichen

## Logs überprüfen

```powershell
# Service-Logs ansehen
docker logs score-analysis-project-tacxtac -f

# Health-Check
curl http://localhost:8004/health

# RabbitMQ Management UI
# http://localhost:15672 (admin/admin)
```

## Ausgabe-Queues überprüfen

Im RabbitMQ Management UI (http://localhost:15672):
- Queue: `tacXtac_score_queue` sollte 1 Nachricht enthalten (JSON)
- Queue: `tacXtac_score_csv_queue` sollte 1 Nachricht enthalten (CSV)

## JSON-Output Format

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
    },
    ...
  ]
}
```

## Troubleshooting

### Fehler: "Datei nicht gefunden"
Stelle sicher, dass die Excel-Datei im `data/SMS` Ordner vorhanden ist.

### Fehler: "Nachricht konnte nicht geroutet werden"
- Stelle sicher, dass RabbitMQ läuft: `docker-compose ps rabbitmq`
- Stelle sicher, dass der Service läuft: `docker-compose ps score-analysis-project-tacxtac`

### Fehler: "Output queue not found"
Der Service benötigt **semantic-model-generator**, um die Output-Queue `tacXtac_score_queue` zu erstellen:
```powershell
docker-compose up -d semantic-model-generator
```

## Ungültige Nachrichten testen

### Test: Falscher update-part (sollte in DLQ landen)
Editiere `test_send_message.ps1` und ändere `update-part` von `2` auf einen anderen Wert (z.B. `1` oder `3`).

Die Nachricht sollte in der Dead Letter Queue `tacXtac_data_dlq` landen.

### Test: Fehlende Datei
Entferne das Feld `tactics_file` aus der JSON-Nachricht.

Die Nachricht sollte ebenfalls in `tacXtac_data_dlq` landen.

## Unterschied zu QAxTactics Service

| Aspekt | QAxTactics | TacticsxTactics |
|--------|-----------|-----------------|
| Input Queue | `qaXtac_data_queue` | `tacXtac_data_queue` |
| Update-Part | 3 | 2 |
| Input Dateien | 2 Excel (QA + Tactics) | 1 Excel (Tactics) |
| Analyse | QA×Tactic Paare | Tactic×Tactic Paare |
| Output Queue (JSON) | `qaXtac_score_queue` | `tacXtac_score_queue` |
| Output Queue (CSV) | `qaXtac_score_csv_queue` | `tacXtac_score_csv_queue` |
| Port | 8003 | 8004 |

## Service Dependencies

```
RabbitMQ (healthy)
    ↓
semantic-model-generator (started)
    ↓
score-analysis-project-tacxtac
```

Der Service startet erst, wenn:
1. RabbitMQ healthy ist
2. semantic-model-generator gestartet ist (erstellt die Output-Queue)
