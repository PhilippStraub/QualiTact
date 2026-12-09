# Semantic Model Provider - API Design

## Übersicht

Der Semantic Model Provider Service stellt das QualiTact-Modell aus der Fuseki-Datenbank über eine REST API bereit. Der Service liefert das vollständige Modell sowie spezifische Listen und gefilterte Ansichten.

## Design-Entscheidungen

### 1. Vollständiges Modell zum Frontend senden

**Entscheidung:** Das gesamte QualiTact-Modell wird über `/api/model` an das Frontend gesendet. Das Filtering erfolgt clientseitig.

**Begründung:**
- Modellgröße: 460 KB TTL (~100-120 KB gzipped) ist optimal für Caching
- Frontend-Filtering bereits implementiert
- Maximales Caching möglich (24h)
- Schnelle UX ohne API-Calls bei Filter-Änderungen
- Offline-fähigkeit
- Reduzierte Server-Last

**Wann nicht geeignet:**
- Modell > 5-10 MB
- Sensible Daten (selektiver Zugriff nötig)
- Häufige Modell-Änderungen

### 2. TTL-Format beibehalten

**Entscheidung:** Das Modell wird als TTL (Turtle) ausgeliefert, nicht als JSON.

**Begründung:**
- TTL-Parsing bereits im Frontend implementiert
- Kein Konvertierungsaufwand auf Server-Seite
- SPARQL-Queries im Frontend möglich
- Semantic Web Standards korrekt umgesetzt
- Direkt von Fuseki ohne Transformation

**Content-Type:** `text/turtle; charset=utf-8`

### 3. HTTP-Kompression

**Implementation:** GZipMiddleware in FastAPI

```python
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=1000)
```

**Ergebnis:**
- 460 KB → ~100-120 KB Transfer
- Automatische De-/Kompression durch Browser
- Transparenter Prozess

**Alternative:** Brotli für ~10-15% bessere Kompression

### 4. Aggressive Caching-Strategie

**Cache-Control Header:** `public, max-age=86400` (24 Stunden)

**Begründung:**
- Modell ändert sich selten
- Reduziert Server-Last erheblich
- Verbessert Response-Zeit nach erstem Load
- Browser-Cache nutzen

**Zusätzlich empfohlen:**
- ETag für Conditional Requests
- Last-Modified Header

## API Endpoints

### `/api/model`

Liefert das vollständige QualiTact-Modell als TTL.

**Method:** GET  
**Content-Type:** `text/turtle; charset=utf-8`  
**Cache-Control:** `public, max-age=86400`  
**Größe:** ~460 KB (ungzipped), ~100-120 KB (gzipped)

**Response:**
```turtle
@prefix : <http://qualitact.org/ontology#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .

:Security rdf:type :QualityAttribute .
:Performance rdf:type :QualityAttribute .
# ... vollständiges Modell
```

**Verwendung:**
- Frontend lädt einmalig beim Start
- Browser cached für 24h
- Alle Filterungen erfolgen clientseitig

---

### `/api/model/quality-attributes`

Liefert eine Liste der verfügbaren Qualitätsattribute als JSON.

**Method:** GET  
**Content-Type:** `application/json`  
**Cache-Control:** `public, max-age=86400`

**Response:**
```json
[
  {
    "id": "Functional_suitability"
  },
  {
    "id": "Maintainability"
  }
]
```

**Verwendung:**
- Für UI-Dropdowns/Selects
- Lightweight Alternative zum vollständigen Modell
- ~2 KB

---

### `/api/model/tactics`

Liefert eine Liste aller verfügbaren Taktiken als JSON.

**Method:** GET  
**Content-Type:** `application/json`  
**Cache-Control:** `public, max-age=86400`

**Response:**
```json
[
  {
    "id": "Training_loss_early_stopping",
    "type": "ImplementationTactic"
  },
  {
    "id": "Fault_tolerant_training",
    "type": "DesignTactic"
  }
]
```

**Verwendung:**
- Für UI-Dropdowns/Selects
- ~5 KB

---

### `/api/model/tactics/design-tactics`

Liefert eine Liste der verfügbaren Design-Taktiken als JSON.

**Method:** GET  
**Content-Type:** `application/json`  
**Cache-Control:** `public, max-age=86400`

**Response:**
```json
[
  {
    "id": "Fault_tolerant_training",
    "type": "DesignTactic"
  }
]
```

**Filter:** Nur Taktiken mit `type: "design"`

---

### `/api/model/tactics/implementation-tactics`

Liefert eine Liste der verfügbaren Implementation-Taktiken als JSON.

**Method:** GET  
**Content-Type:** `application/json`  
**Cache-Control:** `public, max-age=86400`

**Response:**
```json
[
  {
    "id": "Training_loss_early_stopping",
    "type": "ImplementationTactic"
  }
]
```

**Filter:** Nur Taktiken mit `type: "implementation"`

---

### `/api/model/tactics/relevant`

Liefert eine gefilterte Liste relevanter Taktiken basierend auf ausgewählten Qualitätsattributen. Neben den qas ist als der score zu filtern, dieser wird über eine config.py aus der container env entnommen. Siehe dazu andere Projekte in diesem Verzeichnis. Die Definition und die Reference benötigen Services, die zu diesen Zeitpunkt noch nicht implementiert sind. 

**Method:** GET  
**Content-Type:** `application/json`

**Query Parameters:**
- `qa` (mindestens 1x erforderlich, mehrfach möglich): IDs der Qualitätsattribute
  - Beispiel: `?qa=1&qa=2&qa=3`
- `includeTacticRelations` (optional): Boolean, ob Taktik-Relationen inkludiert werden sollen
  - Default: `false`

**Beispiele:**
```
GET /api/model/tactics/relevant?qa=qa_security&qa=qa_performance
GET /api/model/tactics/relevant?qa=qa_security&qa=qa_performance&includeTacticRelations=true
```

**Response:**
```json
{
  "Tactics": [
    {
      "Tactic": "Meta-learning",
      "Type": "Tactic",
      "Definition": "<<Feature will be added later>>",
      "DefinitionReferences": "<<Feature will be added later>>",
      "Affects": [
        {
          "Tactic": "Few-shot_learning",
          "Type": "Tactic",
          "Definition": "<<Feature will be added later>>",
          "DefinitionReferences": "<<Feature will be added later>>",
          "Score": 0.2698
        },
        {
          "Tactic": "Adapter_module",
          "Type": "Tactic",
          "Definition": "<<Feature will be added later>>",
          "DefinitionReferences": "<<Feature will be added later>>",
          "Score": 0.1596
        }
      ]
    },
    {
      "Tactic": "Task-level_parallelism_on_CNN_layer-level",
      "Type": "Tactic",
      "Definition": "<<Feature will be added later>>",
      "DefinitionReferences": "<<Feature will be added later>>"
    },
    {
      "Tactic": "Few-shot_learning",
      "Type": "Tactic",
      "Definition": "<<Feature will be added later>>",
      "AffectedBy": [
        {
          "Tactic": "Meta-learning",
          "Type": "Tactic",
          "Definition": "<<Feature will be added later>>",
          "DefinitionReferences": "<<Feature will be added later>>",
          "Score": 0.2698
        }
      ]
    },
}
```

**Hinweis:** Dieser Endpoint liefert **gefilterte/relevante** Taktiken, keine algorithmischen Empfehlungen. Für zukünftige ML-basierte Empfehlungen separaten Endpoint erstellen (z.B. `/api/recommendations`).


## Implementation-Hinweise

### FastAPI Middleware Setup

```python
from fastapi import FastAPI, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

# CORS für Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Für Production anpassen
    allow_methods=["GET"],
)

# Automatische gzip-Kompression
app.add_middleware(GZipMiddleware, minimum_size=1000)
```

### Caching Headers

```python
@app.get("/api/model")
async def get_model(response: Response):
    ttl = fetch_from_fuseki()
    
    response.headers["Content-Type"] = "text/turtle; charset=utf-8"
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["ETag"] = generate_etag(ttl)
    response.headers["Last-Modified"] = get_last_modified()
    
    return Response(content=ttl, media_type="text/turtle")
```

### Query Parameter Parsing

Für wiederholte Parameter (RESTful Standard):

```python
from fastapi import Query

@app.get("/api/model/tactics/relevant")
async def get_relevant_tactics(
    qa: list[str] = Query(..., min_length=1),  # Mindestens 1 erforderlich
    includeTacticRelations: bool = Query(default=False)
):
    # qa ist automatisch eine Liste: ["qa1", "qa2", "qa3"]
    # bei ?qa=qa1&qa=qa2&qa=qa3
    # Filter logic...
```

### Frontend Caching Beispiel

```javascript
// Einmalig laden beim App-Start
let cachedModel = null;

async function loadModel() {
    if (!cachedModel) {
        const response = await fetch('/api/model');
        const ttl = await response.text();
        cachedModel = await parseTTL(ttl);
    }
    return cachedModel;
}

// Clientseitiges Filtering
function filterByQAs(selectedQAIds) {
    // Filter auf cachedModel anwenden
}
```

---

## Performance-Metriken

**Erwartete Performance:**
- **Download:** ~100 KB (gzipped) bei ~10 Mbps → ~0.08s
- **Parse-Zeit:** 10-50ms (abhängig vom TTL-Parser)
- **Memory:** ~1-2 MB im Browser
- **Cache-Hit:** 0ms (Browser-Cache)

**Bottlenecks:**
- Fuseki Query-Zeit (zu optimieren in Fuseki-Konfiguration)
- TTL-Parsing im Frontend (ggf. Web Worker nutzen)

---

## Umgebungsvariablen

Konfigurierbare Parameter für `/api/model/tactics/relevant`:

```env
# Default Scores für Relationen (wenn nicht via Parameter übergeben)
DEFAULT_MIN_QA_SCORE=0.7
DEFAULT_MIN_TACTIC_SCORE=0.5

# Fuseki Connection
FUSEKI_URL=http://fuseki:3030/qualitact
FUSEKI_DATASET=qualitact

# Caching
CACHE_DURATION_SECONDS=86400  # 24h
```

---

## Versionierung

**Aktuell:** v1 (implizit)

**Bei Breaking Changes:** URL-basierte Versionierung empfohlen:
```
/api/v1/model
/api/v2/model
```

Oder Header-basiert:
```
Accept: application/vnd.qualitact.v2+turtle
```
