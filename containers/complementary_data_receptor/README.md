# Complementary Data Receptor

Service for managing complementary data (tactics and quality attributes) synchronized with the semantic model provider.

## Overview

This service provides REST API endpoints for managing tactics and quality attributes. It synchronizes its data with the semantic model provider and stores complementary information in MongoDB.

## Features

- **Automatic Synchronization**: Synchronizes tactics and quality attributes with semantic_model_provider on startup and when receiving update notifications via RabbitMQ
- **FastAPI REST Endpoints**: Provides endpoints for managing tactics and quality attributes
- **MongoDB Storage**: Persists complementary data in MongoDB
- **RabbitMQ Integration**: Consumes update notifications from semantic_model_aggregator

## API Endpoints

### Tactics

- `PUT /api/model/tactics/{tactic_id}/definition` - Update tactic definition
- `POST /api/model/tactics/{tactic_id}/examples` - Add example to tactic
- `PUT /api/model/tactics/{tactic_id}/examples/{example_id}` - Update tactic example
- `DELETE /api/model/tactics/{tactic_id}/examples/{example_id}` - Delete tactic example

### Quality Attributes

- `PUT /api/model/quality-attributes/{qa_id}/definition` - Update quality attribute definition

### Import

- `POST /api/model/complementary-data` - Import complementary data from JSON

**Note:** The export endpoint is available in the `complementary_data_provider` component.

#### Import Endpoint

**POST** `/api/model/complementary-data`

Imports complementary data from JSON and replaces existing entries based on ID matching.

**Request Body Example:**

The request body can be:
1. **Full export format** (with metadata) - directly from `complementary_data_provider` GET response
2. **Simplified format** (without metadata) - only the required data

**Option 1 - Full Export Format:**

```json
{
  "response": {
    "metadata": {
      "timestamp": "2026-03-03T14:30:00Z",
      "version": "1.0",
      "statistics": {
        "total_tactics": 10,
        "total_quality_attributes": 5,
        "total_examples": 15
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

**Option 2 - Simplified Format (without metadata):**

```json
{
  "response": {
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

**Important Notes:**
- **Request Format Options**: 
  - Can accept the full export response from `complementary_data_provider` (with `response` wrapper and `metadata`)
  - Or a simplified version with only `tactics` and `quality-attributes` (metadata is **optional**)
  - Metadata (if present) is ignored during import - only the data arrays are processed
- **Prerequisites**: Tactic and Quality Attribute IDs must already exist in the database (created by uploading a semantic model via the 4 Excel files)
- **ID Matching**: The import matches tactics/QAs by their `id` field
- **Complete Replacement**: Matched entries are completely replaced with the imported data
- **Example IDs**: Example IDs from the import are ignored; new IDs are generated automatically to prevent collisions between systems
- **Timestamps**: `createdAt` and `lastEditedAt` are set to the import time

**Response Example:**

```json
{
  "message": "Import completed",
  "statistics": {
    "tactics": {
      "in_import": 10,
      "matched": 8,
      "unmatched_in_import": ["New_Tactic", "Another_Tactic"],
      "not_in_import": ["Old_Tactic_Not_In_Import"]
    },
    "quality_attributes": {
      "in_import": 5,
      "matched": 4,
      "unmatched_in_import": ["Reliability"],
      "not_in_import": ["Reliability_"]
    }
  },
  "updated_tactics": ["Caching", "Load_Balancer", "Circuit_Breaker"],
  "updated_quality_attributes": ["Performance", "Security", "Maintainability"]
}
```

**Response Fields Explained:**
- `in_import`: Total number of IDs in the import JSON
- `matched`: Number of IDs that were found in the database and updated
- `unmatched_in_import`: IDs in the import JSON that were NOT found in the database (not imported)
- `not_in_import`: IDs in the database that were NOT in the import JSON (not modified)

**Use Case - ID Mismatch Detection:**

The `unmatched_in_import` and `not_in_import` fields help identify ID mismatches. For example:
- Import contains: `"Modifiability"`
- Database contains: `"Modifiability_"`
- Response shows: `unmatched_in_import: ["Modifiability"]` and `not_in_import: ["Modifiability_"]`
- This indicates an ID mismatch that needs to be corrected

**Workflow Example:**

1. Export data from Production (using complementary_data_provider):
   ```bash
   curl http://prod-provider:8001/api/model/complementary-data > backup.json
   ```

2. Import to Test environment (using complementary_data_receptor):
   ```bash
   curl -X POST http://test-receptor:8000/api/model/complementary-data \
     -H "Content-Type: application/json" \
     -d @backup.json
   ```

3. Review the import statistics to see which IDs were matched and which were not

### Health

- `GET /health` - Health check endpoint

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `MONGODB_URL` | MongoDB connection URL | Required |
| `MONGODB_DATABASE` | MongoDB database name | `qualitact` |
| `RABBITMQ_URL` | RabbitMQ connection URL | Required |
| `UPDATE_INFO_QUEUE` | Queue for update notifications | `update_info_queue` |
| `UPDATE_INFO_DLQ` | Dead letter queue for failed updates | `update_info_dlq` |
| `SEMANTIC_MODEL_PROVIDER_URL` | URL of semantic model provider | `http://semantic-model-provider:8000` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Running the Service

### With Docker Compose

```bash
docker-compose up --build complementary-data-receptor
```

### Development Mode

```bash
cd containers/complementary_data_receptor
poetry install
poetry run complementary-data-receptor
```

## Data Model

### Tactics Collection

```json
{
  "_id": "tactic_id",
  "name": "Tactic Name",
  "definition": "Tactic definition text",
  "definitionReferences": [12, 13, 14],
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
  ],
  "lastSyncedAt": "2026-02-17T10:00:00Z"
}
```

### Quality Attributes Collection

```json
{
  "_id": "qa_id",
  "name": "Quality Attribute Name",
  "definition": "Definition text",
  "definitionReferences": ["ISO25010", "doi:10.258/123475"],
  "lastSyncedAt": "2026-02-17T10:00:00Z"
}
```

## Dependencies

- MongoDB: For storing complementary data
- RabbitMQ: For receiving update notifications
- semantic_model_provider: For synchronizing tactics and quality attributes
