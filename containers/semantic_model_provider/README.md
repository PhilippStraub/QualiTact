# Semantic Model Provider Service

REST API service that provides the QualiTact semantic model from Apache Jena Fuseki.

## Features

- **Full Model Export**: Delivers complete TTL model with aggressive caching
- **Filtered Lists**: Quality Attributes, Tactics (Design/Implementation)
- **Relevant Tactics**: Filtered by Quality Attributes and Scores
- **GZip Compression**: Automatic compression for reduced bandwidth
- **Health Checks**: Monitors Fuseki connectivity

## API Endpoints

### `/health`
Health check endpoint

**Response:**
```json
{
  "status": "ok",
  "fuseki": "connected"
}
```

### `/api/model`
Returns complete QualiTact model as TTL

- **Content-Type:** `text/turtle; charset=utf-8`
- **Cache-Control:** `public, max-age=86400` (24 hours)
- **Size:** ~460 KB (uncompressed), ~100-120 KB (gzipped)

### `/api/model/quality-attributes`
Returns list of Quality Attributes

**Response:**
```json
[
  {"id": "Functional_suitability"},
  {"id": "Maintainability"}
]
```

### `/api/model/tactics`
Returns list of all Tactics

### `/api/model/tactics/design-tactics`
Returns list of Design Tactics only

### `/api/model/tactics/implementation-tactics`
Returns list of Implementation Tactics only

### `/api/model/tactics/relevant`
Returns filtered tactics based on Quality Attributes and Scores

**Query Parameters:**
- `qa` (required, multiple): Quality Attribute IDs
- `includeTacticRelations` (optional): Include tactic-to-tactic relations (default: false)

**Example:**
```
GET /api/model/tactics/relevant?qa=Security&qa=Performance&includeTacticRelations=true
```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `FUSEKI_URL` | Fuseki endpoint URL | *required* |
| `FUSEKI_DATASET` | Dataset name | `qualiTact` |
| `FUSEKI_USER` | Authentication user | - |
| `FUSEKI_PASSWORD` | Authentication password | - |
| `DEFAULT_MIN_QA_SCORE` | Minimum score for QA-Tactic relations | `0.1` |
| `DEFAULT_MIN_TACTIC_SCORE` | Minimum score for Tactic-Tactic relations | `0.1` |
| `CACHE_DURATION_SECONDS` | Cache duration for static endpoints | `86400` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `GRAPH_URI` | Graph URI in Fuseki | `http://example.org/qualitact` |

## Development

Start with live-reload:
```bash
docker-compose up semantic-model-provider
```

## Testing

Test API endpoints:
```powershell
.\test_api.ps1
```
