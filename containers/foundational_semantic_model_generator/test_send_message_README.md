# Test-Nachrichten für foundational_semantic_model_generator

Dieses Verzeichnis enthält Scripts zum Testen des Services durch Senden von Nachrichten an die `foundation_data_queue`.

## 🚀 Schnellstart

### Python-Script (Empfohlen)

1. **Pika installieren:**
   ```powershell
   pip install pika
   ```

2. **Excel-Dateien bereitstellen:**
   - Kopiere die Dateien nach `input/SMS/` oder passe die Pfade in `test_send_message.py` an

3. **Script ausführen:**
   ```powershell
   python test_send_message.py
   ```

### PowerShell-Script

1. **Excel-Dateien bereitstellen:**
   - Kopiere die Dateien nach `input\SMS\` oder passe die Pfade in `test_send_message.ps1` an

2. **Script ausführen:**
   ```powershell
   .\test_send_message.ps1
   ```

## 🖥️ RabbitMQ Management UI

### Manuelles Senden über Web-Interface

1. **Öffne RabbitMQ Management UI:**
   - URL: http://localhost:15672
   - Login: `admin` / `admin`

2. **Navigiere zu Queues:**
   - Klicke auf "Queues" → `foundation_data_queue`
   - Falls Queue nicht existiert, wird sie automatisch beim Service-Start erstellt

3. **Nachricht senden:**
   - Scrolle zu "Publish message"
   
   **Headers:**
   ```
   update-id: test-001
   update-part: 1
   ```
   
   **Payload (JSON):**
   ```json
   {
     "tactics_file": "<BASE64_ENCODED_XLSX>",
     "qa_file": "<BASE64_ENCODED_XLSX>"
   }
   ```

4. **Klicke auf "Publish message"**

### Base64-Encoding in PowerShell

```powershell
# Datei zu Base64 kodieren
$bytes = [System.IO.File]::ReadAllBytes("input\SMS\tactic-classification-overview.xlsx")
$base64 = [Convert]::ToBase64String($bytes)
$base64 | Set-Clipboard
Write-Host "Base64 in Zwischenablage kopiert!"
```

## 📝 Erwartetes Nachrichtenformat

**Queue:** `foundation_data_queue`

**Message Headers:**
- `update-id`: String (beliebiger eindeutiger Identifier)
- `update-part`: Integer `1` (nur dieser Wert wird akzeptiert!)

**Message Body (JSON):**
```json
{
  "tactics_file": "UEsDBBQABgAIAAAAIQBi7p1o...",
  "qa_file": "UEsDBBQABgAIAAAAIQCfiPqM..."
}
```

## 🔍 Verarbeitung prüfen

### Service-Logs ansehen (Docker)
```powershell
docker logs foundational-semantic-model-generator -f
```

### Erwartete Log-Ausgabe:
```
INFO | Subscribing to queue: foundation_data_queue...
INFO | [foundation] Processing message with update-id: test-001, update-part: 1
INFO | Successfully loaded tactics Excel file with 42 rows
INFO | Successfully loaded quality attributes Excel file with 15 rows
INFO | [foundation] Successfully generated TTL model for update-id: test-001
INFO | Published TTL model to queue 'foundation_model_queue'...
```

### Output Queue prüfen
```powershell
# In RabbitMQ Management UI:
# Queues → foundation_model_queue → "Get messages"
```

Die Nachricht sollte ein TTL/Turtle-Format enthalten:
```turtle
@prefix : <http://example.org/> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
...
:Detect_Anomalies rdf:type :Tactic .
:Performance rdf:type :QualityAttribute .
```

## ⚠️ Troubleshooting

### Nachricht landet in DLQ
**Mögliche Ursachen:**
- `update-part` ist nicht `1`
- `update-id` Header fehlt
- Body ist kein valides JSON
- `tactics_file` oder `qa_file` fehlt im Body
- Base64-Encoding ist invalide

**Prüfen:**
```powershell
# DLQ in RabbitMQ Management UI ansehen:
# Queues → foundation_data_dlq → "Get messages"
```

### Service reagiert nicht
1. Health-Check: `curl http://localhost:8002/health`
2. RabbitMQ-Verbindung prüfen: Logs ansehen
3. Queue existiert: RabbitMQ Management UI → Queues

## 📚 Weitere Infos

- Service-Dokumentation: [`README.md`](../README.md)
- Docker Compose: [`../../docker-compose.yaml`](../../docker-compose.yaml)
