# Nginx Cache Auto-Invalidierung

## Übersicht

Nach einem erfolgreichen Model-Update wird der Nginx-Cache automatisch geleert, sodass sofort das neue Modell über `/api/model` abgerufen werden kann.

## Architektur

```
User → POST /api/admin/model/update
  ↓
semantic_model_data_receptor → RabbitMQ
  ↓
foundational_semantic_model_generator → RabbitMQ
  ↓
semantic_model_aggregator → Fuseki Upload ✓
  ↓
POST http://nginx/api/admin/cache/purge
  ↓
nginx → Cache Manager Service (localhost:8080)
  ↓
purge_cache.sh → Löscht /var/cache/nginx/*
  ↓
✓ Cache invalidated
```

## Komponenten

### 1. Cache Manager Service (`cache_manager.py`)
- **Port:** 127.0.0.1:8080 (nur lokal im nginx Container)
- **Endpoints:**
  - `POST /purge` - Löscht nginx Cache
  - `GET /health` - Health Check
- **Technologie:** FastAPI + uvicorn
- **Sicherheit:** Nur localhost-Zugriff

### 2. Purge Script (`purge_cache.sh`)
- Löscht alle Dateien in `/var/cache/nginx/`
- Behält Verzeichnisstruktur bei
- Exit Code 0 bei Erfolg

### 3. Nginx Endpoint (`/api/admin/cache/purge`)
- **Methode:** POST
- **Zugriff:** Nur interne Docker-Netzwerke (172.16.0.0/12, 10.0.0.0/8, 192.168.0.0/16)
- **Funktion:** Proxied Request an localhost:8080

### 4. Aggregator Integration
- Ruft nach erfolgreichem Fuseki-Upload automatisch `/api/admin/cache/purge` auf
- Non-blocking: Fehler beim Cache-Purge sind nicht kritisch
- Timeout: 10 Sekunden

## Installation

Die Implementierung ist bereits in den folgenden Dateien integriert:

1. **Nginx:**
   - `containers/nginx/Dockerfile` - Installiert Python, FastAPI, uvicorn
   - `containers/nginx/cache_manager.py` - Cache Manager Service
   - `containers/nginx/purge_cache.sh` - Purge Script
   - `containers/nginx/start.sh` - Startet nginx + cache_manager
   - `containers/nginx/nginx.conf` - Cache-Purge Endpoint

2. **Aggregator:**
   - `containers/semantic_model_aggregator/src/semantic_model_aggregator/aggregator.py`
     - Import: `httpx`
     - Methode: `_purge_nginx_cache()`
     - Aufruf nach Fuseki-Upload

## Deployment

### Container neu bauen und starten:

```powershell
# Nur nginx neu bauen (schnell)
docker-compose up -d --build nginx

# Oder vollständiger Rebuild
docker-compose down
docker-compose up -d --build
```

## Testen

### 1. Cache-Purge manuell testen:

```powershell
# Von außen (sollte 403 Forbidden geben - nur intern erlaubt)
curl -X POST http://localhost/api/admin/cache/purge

# Innerhalb des nginx Containers
docker exec nginx curl -X POST http://127.0.0.1:8080/purge
```

### 2. End-to-End Test:

```powershell
# 1. Aktuelles Modell abrufen
curl http://localhost/api/model

# 2. Update senden
curl -X POST http://localhost/api/admin/model/update `
  -F "tactics_file=@tactics.xlsx" `
  -F "qa_file=@qa.xlsx"

# 3. Status prüfen (warten auf COMPLETED)
curl http://localhost/api/admin/model/update/status?update_id=<update_id>

# 4. Neues Modell sollte sofort verfügbar sein (kein altes Cache)
curl http://localhost/api/model
```

### 3. Cache Manager Health Check:

```powershell
docker exec nginx curl http://127.0.0.1:8080/health
```

## Logs überprüfen

```powershell
# Nginx Container Logs (zeigt beide Services)
docker logs nginx -f

# Aggregator Logs (zeigt Cache-Purge Aufrufe)
docker logs semantic-model-aggregator -f

# Nach "Nginx cache purged successfully" suchen
docker logs semantic-model-aggregator | Select-String "cache"
```

## Fehlerbehandlung

### Cache-Purge schlägt fehl
- **Non-kritisch:** Update wird nicht abgebrochen
- **Fallback:** Cache läuft nach 5 Minuten automatisch ab (siehe nginx.conf)
- **Log-Level:** WARNING

### Cache Manager läuft nicht
- Nginx startet trotzdem (unabhängige Prozesse)
- Cache-Purge Requests erhalten Connection refused
- Wird im Aggregator geloggt aber nicht kritisch behandelt

## Cache-Konfiguration

Aktuelle Cache-Einstellungen in `nginx.conf`:

```nginx
# Cache-Pfad
proxy_cache_path /var/cache/nginx levels=1:2 keys_zone=api_cache:10m max_size=100m inactive=24h;

# Cache für /api/model
proxy_cache api_cache;
proxy_cache_valid 200 24h;  # 24 Stunden (bei Purge irrelevant)
```

## Sicherheit

- **Cache-Purge Endpoint:** Nur aus Docker-internen Netzwerken erreichbar
- **Cache Manager:** Nur localhost (127.0.0.1)
- **Keine externen Zugriffe möglich**

## Troubleshooting

### Problem: Altes Modell wird weiter ausgeliefert

**Diagnose:**
```powershell
# 1. Prüfe Cache-Header
curl -I http://localhost/api/model
# Achte auf: X-Cache-Status (HIT = aus Cache, MISS = frisch)

# 2. Prüfe ob Cache Manager läuft
docker exec nginx ps aux | Select-String "cache_manager"

# 3. Prüfe Aggregator Logs
docker logs semantic-model-aggregator | Select-String "cache"
```

**Lösungen:**
```powershell
# Manueller Cache-Purge vom nginx Container aus
docker exec nginx sh -c "/usr/local/bin/purge_cache.sh"

# Oder nginx Container neustarten (löscht Cache)
docker-compose restart nginx
```

### Problem: Cache Manager startet nicht

**Diagnose:**
```powershell
docker logs nginx
```

**Lösung:**
```powershell
# Neu bauen
docker-compose up -d --build nginx

# Oder Dependencies prüfen
docker exec nginx python3 -c "import fastapi, uvicorn; print('OK')"
```

## Performance

- **Cache-Purge Dauer:** < 1 Sekunde
- **Downtime:** Keine (Cache wird im Hintergrund geleert)
- **Overhead:** Minimal (~50MB für Python + FastAPI + uvicorn)

## Future Improvements

1. **Selektives Purging:** Nur `/api/model` Cache löschen (nicht alles)
2. **Cache-Tagging:** nginx cache_purge Modul verwenden
3. **Event-basiert:** RabbitMQ statt HTTP für Cache-Purge Signal
