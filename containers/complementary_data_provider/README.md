# Complementary Data Provider

Service for providing complementary data (tactics and quality attributes) from MongoDB via REST API.

## Overview

This service provides read-only REST API endpoints for retrieving tactics and quality attributes stored in MongoDB. It is designed to be used internally by the `semantic_model_provider` service as well as externally by end users.

## Features

- **Read-Only REST API**: Provides GET endpoints for tactics and quality attributes
- **Internal API**: Optimized endpoints for `semantic_model_provider` with optional field filtering
- **Public API**: Full-featured endpoints for external consumers
- **MongoDB Storage**: Reads complementary data from MongoDB
- **Health Check**: Provides health status endpoint for monitoring

## API Endpoints

### Internal API

Internal endpoints designed for use by `semantic_model_provider`:

- `GET /internal-api/model/tactics?t=id1&t=id2&plantUml=false&examples=false` - Get multiple tactics with optional field filtering
- `GET /internal-api/model/quality-attributes?qa=id1&qa=id2` - Get multiple quality attributes

### Public API - Tactics

- `GET /api/model/tactics/{tactic_id}` - Get single tactic with all details
- `GET /api/model/tactics/{tactic_id}/examples` - Get tactic code examples
- `GET /api/model/tactics/{tactic_id}/definition` - Get tactic definition and references

### Public API - Quality Attributes

- `GET /api/model/quality-attributes/{qa_id}` - Get single quality attribute with all details
- `GET /api/model/quality-attributes/{qa_id}/definition` - Get quality attribute definition and references

### Export

- `GET /api/model/complementary-data` - Export all complementary data as JSON

#### Export Endpoint

**GET** `/api/model/complementary-data`

Exports all complementary data (tactics and quality attributes) as a JSON document. This can be used for:
- Creating backups
- Transferring data between different installations
- Migrating data from production to test environments

**Response Example:**

```json
{
  "response": {
    "metadata": {
      "timestamp": "2026-03-03T14:30:00Z",
      "version": "1.0",
      "statistics": {
        "total_tactics": 15,
        "total_quality_attributes": 8,
        "total_examples": 23
      }
    },
    "tactics": [
      {
        "id": "Caching",
        "name": "Caching",
        "definition": "Store data temporarily to improve performance",
        "definitionReferences": ["1", "2"],
        "plantUML": "@startuml\\n...\\n@enduml",
        "examples": [
          {
            "id": "507f1f77bcf86cd799439011",
            "title": "Redis Cache Example",
            "language": "python",
            "code": "import redis\\n...",
            "createdAt": "2026-02-17T10:00:00Z",
            "lastEditedAt": "2026-02-17T10:00:00Z"
          }
        ]
      }
    ],
    "quality-attributes": [
      {
        "id": "Performance",
        "name": "Performance",
        "definition": "Time behavior and resource utilization",
        "definitionReferences": ["ISO25010"]
      }
    ]
  }
}
```

**Response Structure:**
- `response.metadata.timestamp`: Export timestamp
- `response.metadata.version`: Data format version
- `response.metadata.statistics`: Counts of exported items
- `response.tactics`: Array of tactic objects
- `response.quality-attributes`: Array of quality attribute objects

**Use Case:**
1. Export from this service (provider)
2. Import using `complementary_data_receptor` POST endpoint on another system

### Health

- `GET /health` - Health check endpoint

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `MONGODB_URL` | MongoDB connection URL | Required |
| `MONGODB_DATABASE` | MongoDB database name | `qualitact` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Running the Service

### With Docker Compose

```bash
docker-compose up --build complementary-data-provider
```

### Development Mode

```bash
cd containers/complementary_data_provider
poetry install
poetry run complementary-data-provider
```

## Data Model

The service reads from the following MongoDB collections populated by `complementary_data_receptor`:

### Tactics Collection

```json
{
  "_id": "tactic_id",
  "name": "Tactic Name",
  "definition": "Tactic definition text",
  "definitionReferences": ["ref1", "ref2"],
  "plantUML": "@startuml\\n...\\n@enduml",
  "examples": [
    {
      "id": "example_id",
      "title": "Example Title",
      "language": "python",
      "code": "example code",
      "createdAt": "2026-02-17T10:00:00Z",
      "lastEditedAt": "2026-02-17T10:00:00Z"
    }
  ]
}
```

### Quality Attributes Collection

```json
{
  "_id": "qa_id",
  "name": "Quality Attribute Name",
  "definition": "Definition text",
  "definitionReferences": ["ISO25010", "doi:10.258/123475"]
}
```

## Dependencies

- MongoDB: For reading complementary data

## API Documentation

Once the service is running, access the interactive API documentation at:

- Swagger UI: `http://localhost:8011/docs`
- ReDoc: `http://localhost:8011/redoc`

## Testing

Use the provided PowerShell test script:

```powershell
.\test_api.ps1
```
