# Test Send Update - Anleitung

Dieses Skript testet den Semantic Model Data Receptor Service.

## Voraussetzungen

- PowerShell 7+ (empfohlen für beste Kompatibilität)
- Der Service muss laufen (Port 8006)
- **4 Excel-Dateien** im Ordner `test_files/` (siehe unten)

## Setup

1. Erstelle einen Ordner `test_files` im Projektverzeichnis:
   ```powershell
   mkdir test_files
   ```

2. Lege die 4 Excel-Dateien dort ab:
   - `quality-attribute-classification-overview.xlsx`
   - `tactic-classification-overview.xlsx`
   - `data-quality-attributes.xlsx`
   - `data-tactics.xlsx`

## Verwendung

### Einfacher Test (Standardwerte)

```powershell
.\test_send_update.ps1
```

Dies sendet die Dateien aus `.\test_files\` an `http://localhost:8006/model/update` mit einer automatisch generierten Update-ID.

### Mit benutzerdefinierten Parametern

```powershell
# Benutzerdefinierte Update-ID
.\test_send_update.ps1 -UpdateId "my-custom-update-123"

# Andere URL (z.B. Docker-Container)
.\test_send_update.ps1 -Url "http://localhost:8006/model/update"

# Anderer Dateien-Ordner
.\test_send_update.ps1 -FilesDir "C:\MeineExcelDateien"

# Alles kombiniert
.\test_send_update.ps1 -Url "http://localhost:8006/model/update" -UpdateId "test-2024-01" -FilesDir ".\my_files"
```

## Was macht das Skript?

1. **Health Check**: Prüft ob der Service erreichbar und healthy ist
2. **Datei-Prüfung**: Prüft ob alle 4 Excel-Dateien im angegebenen Ordner existieren
3. **Upload**: Sendet die Dateien via Multipart-Form-Data an `/model/update`
4. **Response-Anzeige**: Zeigt die Antwort des Services an

## Erwartete Ausgabe

### Bei Erfolg:

```
================================
Semantic Model Data Receptor Test
================================

Checking service health...
Service Status: ok
RabbitMQ: connected
Dispatcher: initialized

Creating test Excel files...
  Created: quality-attribute-classification-overview.xlsx
  Created: tactic-classification-overview.xlsx
  Created: data-quality-attributes.xlsx
  Created: data-tactics.xlsx

Uploading files to http://localhost:8006/model/update...
Update ID: test-update-20240211-143022

================================
SUCCESS!
================================

Response:
  Status: success
  Update ID: test-update-20240211-143022
  Message: Update test-update-20240211-143022 successfully dispatched to all processing queues
  Queues Published:
    - foundation_data_queue
    - tacXtac_data_queue
    - qaXtac_data_queue

Cleaning up test files...
Done.
```

### Bei Fehler:

Das Skript zeigt:
- HTTP Status Code
- Fehlermeldung
- Detaillierte Error-Informationen (falls verfügbar)

## Troubleshooting

### "Service not reachable"
- Prüfen Sie, ob der Service läuft: `docker-compose ps semantic-model-data-receptor`
- Prüfen Sie die Logs: `docker-compose logs semantic-model-data-receptor`

### "Excel.Application" Fehler
- Stellen Sie sicher, dass Microsoft Excel installiert ist
- AltMissing files in test_files"
- Erstellen Sie den Ordner `test_files`
- Legen Sie die 4 erforderlichen Excel-Dateien dort ab
- Der Service ist nicht mit RabbitMQ verbunden
- Prüfen Sie den Health-Status: `curl http://localhost:8006/health`
- Stellen Sie sicher, dass alle Dependencies laufen (RabbitMQ und Consumer-Services)

## Alternative: cURL

Wenn Sie PowerShell-Probleme haben, können Sie auch cURL verwenden:

```bash
curl -X POST http://localhost:8006/model/update \
  -F "update_id=test-123" \
  -F "quality-attribute-classification-overview.xlsx=@/path/to/qa-classification.xlsx" \
  -F "tactic-classification-overview.xlsx=@/path/to/tactic-classification.xlsx" \
  -F "data-quality-attributes.xlsx=@/path/to/qa-data.xlsx" \
  -F "data-tactics.xlsx=@/path/to/tactic-data.xlsx"
```

## Alternative: Python Requests

```python
import requests

url = "http://localhost:8006/model/update"

files = {
    'quality-attribute-classification-overview.xlsx': open('qa-classification.xlsx', 'rb'),
    'tactic-classification-overview.xlsx': open('tactic-classification.xlsx', 'rb'),
    'data-quality-attributes.xlsx': open('qa-data.xlsx', 'rb'),
    'data-tactics.xlsx': open('tactic-data.xlsx', 'rb')
}

data = {'update_id': 'test-123'}

response = requests.post(url, files=files, data=data)
print(response.json())
```
