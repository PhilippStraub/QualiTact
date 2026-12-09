# Score CSV Receptor - Testing Guide

## Voraussetzungen

1. **RabbitMQ** muss laufen
2. **MongoDB** muss laufen
3. **score-csv-receptor** Service muss laufen
4. (Optional) Score Analysis Services für End-to-End Test

## Schnellstart: Alle Services starten

```powershell
# Alle Services mit Docker Compose starten
docker-compose up --build score-csv-receptor score-analysis-project score-analysis-project-tacxtac
```

## Health-Check

Prüfe ob der Service läuft:

```powershell
# Via PowerShell
Invoke-RestMethod -Uri "http://localhost:8005/health" | ConvertTo-Json -Depth 5

# Via curl
curl http://localhost:8005/health
```

**Erwartete Antwort (healthy):**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "mongodb": "connected",
  "provider": "initialized",
  "input_queues": ["qaXtac_score_csv_queue", "tacXtac_score_csv_queue"],
  "dead_letter_queues": ["qaXtac_score_csv_dlq", "tacXtac_score_csv_dlq"],
  "buffer_status": {
    "buffered_update_ids": 0,
    "total_buffered_messages": 0
  }
}
```

## End-to-End Test

### Option 1: Über Score Analysis Services (empfohlen)

1. Sende Test-Nachrichten an die Score Analysis Services:

```powershell
# QAxTactics
cd score_analysis_project_QAxTactics
.\test_send_message.ps1

# TacticsxTactics
cd ..\score_analysis_project_TacticsxTactics
.\test_send_message.ps1
```

2. Die Score Analysis Services werden CSV-Dateien an den CSV-Receptor senden

3. Prüfe die Logs:
```powershell
docker logs score-csv-receptor -f
```

### Option 2: Direkt CSV-Nachrichten senden

Verwende das PowerShell-Skript `test_send_csv.ps1`:

```powershell
.\test_send_csv.ps1
```

Dieses Skript:
- Sendet zwei CSV-Nachrichten (update_part=2 und update_part=3)
- Mit der gleichen `update_id`
- Der CSV-Receptor sollte beide empfangen und in GridFS speichern

## Monitoring

### 1. Service Logs

```powershell
# Live logs anzeigen
docker logs score-csv-receptor -f

# Letzte 100 Zeilen
docker logs score-csv-receptor --tail 100
```

**Erwartete Log-Meldungen:**
```
INFO - Declaring input queue: qaXtac_score_csv_queue with DLX -> qaXtac_score_csv_dlq
INFO - Input queue 'qaXtac_score_csv_queue' successfully declared with DLX
INFO - Message received: update_id=test-001, part=3, type=qaxtac, size=1234 bytes
INFO - Message received: update_id=test-001, part=2, type=tacxtac, size=5678 bytes
INFO - Both parts for update_id=test-001 present -> storing to GridFS
INFO - Successfully stored both CSV files for update_id=test-001
```

### 2. RabbitMQ Management UI

1. Öffne: http://localhost:15672
2. Login: admin / admin
3. Gehe zu "Queues"
4. Prüfe:
   - `qaXtac_score_csv_queue` - sollte existieren
   - `tacXtac_score_csv_queue` - sollte existieren
   - Nachrichtenzahlen (sollten 0 sein wenn verarbeitet)

### 3. MongoDB

```powershell
# MongoDB Shell öffnen
docker exec -it mongodb mongosh -u admin -p admin

# In MongoDB Shell:
use qualitact

# GridFS Collections anzeigen
show collections
# Erwartete Collections: fs.files, fs.chunks

# Gespeicherte Dateien anzeigen
db.fs.files.find().pretty()

# Nur qualitact_scores Dateien
db.fs.files.find({"metadata.collection_id": "qualitact_scores"}).pretty()

# Beispiel-Output:
{
  "_id": ObjectId("..."),
  "filename": "qaXtac_scores_test-001.csv",
  "length": 1234,
  "uploadDate": ISODate("2026-02-11T..."),
  "metadata": {
    "collection_id": "qualitact_scores",
    "update_id": "test-001",
    "update_part": 3,
    "upload_timestamp": ISODate("2026-02-11T...")
  }
}
```

## Testszenarien

### ✅ Erfolgreicher Fall: Beide Teile ankommen

1. Sende beide CSV-Nachrichten mit gleicher `update_id`
2. **Erwartung:** Beide werden in GridFS gespeichert
3. **Logs:** "Successfully stored both CSV files"

### ⚠️ Unvollständiger Buffer: Nur ein Teil ankommt

1. Sende nur eine CSV-Nachricht (z.B. part=3)
2. Sende dann eine neue Nachricht mit anderer `update_id`
3. **Erwartung:** Erste Nachricht wird in DLQ verschoben
4. **Logs:** "New update_id received, clearing incomplete buffers"

### ❌ Fehlerfall: Fehlende Header

1. Sende Nachricht ohne `update-id` oder `update-part`
2. **Erwartung:** Direkt in DLQ
3. **Logs:** "Message without update-id or update-part header -> REJECTED"

### ❌ Fehlerfall: Falsche update-part

1. Sende Nachricht an `qaXtac_score_csv_queue` mit `update-part=2` (sollte 3 sein)
2. **Erwartung:** In DLQ
3. **Logs:** "Wrong update-part ... -> REJECTED"

### 🔄 Versionskontrolle: Neue update_id überschreibt alte

1. Sende beide CSV-Teile mit `update_id=v1`
2. Warte auf Speicherung
3. Sende beide CSV-Teile mit `update_id=v2`
4. **Erwartung:** Alte Dateien werden gelöscht
5. **MongoDB:** Nur Dateien mit `update_id=v2` vorhanden

## Troubleshooting

### Problem: Service startet nicht

```powershell
# Prüfe Container-Status
docker ps -a | grep score-csv-receptor

# Prüfe Logs
docker logs score-csv-receptor

# Häufige Ursachen:
# - MongoDB nicht verfügbar → Warte auf healthy status
# - RabbitMQ nicht verfügbar → Warte auf healthy status
# - Umgebungsvariablen fehlen → Prüfe docker-compose.yaml
```

### Problem: Queues werden nicht erstellt

**Symptom:** `AMQP error declaring input queue`

**Lösung:**
1. Prüfe ob RabbitMQ läuft: `docker ps | grep rabbitmq`
2. Prüfe RabbitMQ Logs: `docker logs rabbitmq`
3. Prüfe RABBITMQ_URL in docker-compose.yaml
4. Versuche Queue manuell zu löschen (RabbitMQ Management UI)

### Problem: Nachrichten verschwinden

**Symptom:** Nachrichten kommen an aber werden nicht verarbeitet

**Diagnose:**
1. Prüfe Buffer-Status via `/health`
2. Prüfe ob beide `update-part` Werte korrekt sind (2 und 3)
3. Prüfe `update-id` - muss übereinstimmen
4. Prüfe Dead Letter Queue: `docker exec rabbitmq rabbitmqctl list_queues`

### Problem: MongoDB-Verbindung schlägt fehl

```powershell
# Prüfe MongoDB Status
docker ps | grep mongodb

# Teste Verbindung
docker exec -it mongodb mongosh -u admin -p admin --eval "db.adminCommand('ping')"

# Prüfe MongoDB Logs
docker logs mongodb
```

## Performance-Tests

### Viele Updates hintereinander

```powershell
# Sende 10 Updates
for ($i=1; $i -le 10; $i++) {
    # Ändere update_id in test_send_csv.ps1 zu "test-$i"
    .\test_send_csv.ps1
    Start-Sleep -Seconds 2
}

# Erwartung: Nur die letzte Version (test-10) ist in MongoDB
```

### Parallele Nachrichten

Sende gleichzeitig Nachrichten mit verschiedenen `update_id` Werten - sollten parallel verarbeitet werden.

## Aufräumen

### Alle Test-Nachrichten löschen

```powershell
# RabbitMQ Queues leeren
docker exec rabbitmq rabbitmqctl purge_queue qaXtac_score_csv_queue
docker exec rabbitmq rabbitmqctl purge_queue tacXtac_score_csv_queue
docker exec rabbitmq rabbitmqctl purge_queue qaXtac_score_csv_dlq
docker exec rabbitmq rabbitmqctl purge_queue tacXtac_score_csv_dlq
```

### MongoDB GridFS leeren

```powershell
docker exec -it mongodb mongosh -u admin -p admin

# In MongoDB Shell:
use qualitact
db.fs.files.deleteMany({})
db.fs.chunks.deleteMany({})
```

### Services neustarten

```powershell
docker-compose restart score-csv-receptor
```
