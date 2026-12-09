# Score CSV Receptor Service

Microservice that receives CSV score files from analysis services (QAxTactics and TacticsxTactics) via RabbitMQ, buffers them until both parts are received, and stores them in MongoDB GridFS.

## Architecture

This service acts as a **central CSV reception and storage component** in the QualiTact system:

```
Score Analysis QAxTactics  ─→  qaXtac_score_csv_queue  ─┐
                                                          ├─→ CSV Receptor ─→ MongoDB GridFS
Score Analysis TacticsxTactics ─→ tacXtac_score_csv_queue ─┘
```

## Key Features

- **Queue Management**: Creates and manages RabbitMQ queues with Dead Letter Queue configuration
- **Smart Buffering**: Waits for both CSV parts (update_part=2 and update_part=3) before storing
- **Atomic Processing**: Both messages are ACKed only after successful storage to ensure consistency
- **Version Control**: Only keeps the latest version (identified by update_id) in GridFS
- **Error Handling**: 
  - Invalid messages → Dead Letter Queue
  - Incomplete buffers when new update arrives → DLQ (prevents endless requeue loops)
  - Storage errors → Requeue BOTH messages atomically
  - Temporary errors → Requeue for retry
- **Rollback**: If storing fails partially, deletes all files for that update_id and requeues both messages

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `RABBITMQ_URL` | RabbitMQ connection URL | **Required** |
| `MONGODB_URL` | MongoDB connection URL | **Required** |
| `MONGODB_DATABASE` | MongoDB database name | `qualitact` |
| `QAXTAC_SCORE_CSV_QUEUE` | Input queue for QAxTactics CSV | `qaXtac_score_csv_queue` |
| `TACXTAC_SCORE_CSV_QUEUE` | Input queue for TacticsxTactics CSV | `tacXtac_score_csv_queue` |
| `QAXTAC_SCORE_CSV_DLQ` | Dead letter queue for QAxTactics | `qaXtac_score_csv_dlq` |
| `TACXTAC_SCORE_CSV_DLQ` | Dead letter queue for TacticsxTactics | `tacXtac_score_csv_dlq` |
| `LOG_LEVEL` | Logging level | `INFO` |

## Queue Configuration

### Input Queues
- **qaXtac_score_csv_queue**: Expects `update_part=3` (QA x Tactics scores)
- **tacXtac_score_csv_queue**: Expects `update_part=2` (Tactics x Tactics scores)

Both queues are **created by this service** with DLX configuration. Other services connect passively.

### Message Format
Messages must have headers:
- `update-id`: Unique identifier for this update
- `update-part`: Part number (2 or 3)

Body: CSV file as bytes

### Dead Letter Queues
Messages are moved to DLQ when:
- Missing required headers
- Invalid update-part value
- Wrong update-part for the queue
- Incomplete buffer when new update_id arrives (prevents requeue loops)

### Atomic Processing Guarantee
**Both messages are only ACKed after successful GridFS storage.** This ensures:
- If storage fails, BOTH messages are requeued (not just one)
- If a new update_id arrives before both parts are present, incomplete messages are sent to DLQ
- No partial processing: either both CSV files are stored or both messages remain in the queue
- No endless requeue loops: incomplete old buffers are discarded to DLQ when new update_id arrives

## GridFS Storage

### File Naming
Files are stored with naming pattern: `{prefix}_{update_id}.csv`
- QAxTactics: `qaXtac_scores_{update_id}.csv`
- TacticsxTactics: `tacXtac_scores_{update_id}.csv`

### Metadata
Each file includes:
- `collection_id`: Fixed identifier `"qualitact_scores"` for easy retrieval
- `update_id`: Update identifier
- `update_part`: Part number (2 or 3)
- `upload_timestamp`: When the file was stored

### Version Management
- Only the **latest version** is kept
- Old versions are automatically deleted when new files are stored
- Both CSV files must have the same `update_id`

## API Endpoints

### `GET /health`
Health check endpoint returning:
- RabbitMQ connection status
- MongoDB connection status
- Queue information
- Current buffer status

**Example Response (healthy):**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "mongodb": "connected",
  "provider": "initialized",
  "input_queues": ["qaXtac_score_csv_queue", "tacXtac_score_csv_queue"],
  "dead_letter_queues": ["qaXtac_score_csv_dlq", "tacXtac_score_csv_dlq"],
  "buffer_status": {
    "buffered_update_ids": 1,
    "total_buffered_messages": 1
  }
}
```

> **Note:** CSV file retrieval endpoints will be provided by a separate service in the future.

## Docker Deployment

### Build
```bash
docker build -t score-csv-receptor .
```

### Run with docker-compose
```bash
docker-compose up score-csv-receptor
```

The service:
- Depends on `rabbitmq` (healthy) and `mongodb` (healthy)
- Starts **before** the score analysis services
- Exposes port `8000` for health checks

## Development

### Install Dependencies
```bash
poetry install
```

### Run Locally
```bash
poetry run python -m score_csv_receptor.main
```

### Environment Setup
Create a `.env` file with required variables or export them:
```bash
export RABBITMQ_URL="amqp://admin:admin@localhost:5672/"
export MONGODB_URL="mongodb://admin:admin@localhost:27017/"
```

## Error Handling Strategy

| Error Type | Action | Reason |
|------------|--------|--------|
| Missing headers | DLQ | Invalid meDLQ | Prevent endless requeue loops
| Wrong update_part | DLQ | Message routing error |
| Incomplete buffer on new update | Requeue both | Allow later retry |
| GridFS storage failure | Requeue both | Temporary MongoDB issue |
| Partial storage | Rollback + Requeue both | Ensure atomicity |
| MongoDB connection failed | Requeue | Temporary error |
| GridFS storage failed | Requeue + Rollback | Temporary error |

## Dependencies

- **FastAPI**: REST API framework
- **aio-pika**: Async RabbitMQ client
- **motor**: Async MongoDB driver
- **pymongo**: GridFS support
- **uvicorn**: ASGI server

## Integration with Other Services

### Score Analysis Services
Must be configured to:
1. Connect **passively** to CSV queues (don't create them)
2. Publish CSV messages with correct headers
3. Start **after** this service

### MongoDB
- Version: 8.0 (recommended)
- GridFS support required
- Authentication enabled

## Logging

All operations are logged with appropriate levels:
- `INFO`: Normal operations, queue declarations, file storage
- `WARNING`: Fallback to passive mode, buffer clears
- `ERROR`: Connection failures, storage errors
- `DEBUG`: Detailed buffer status

## Monitoring

Monitor via:
1. **Health endpoint**: `/health` (HTTP 200 = OK, 503 = Unhealthy)
2. **Logs**: Check for errors and warnings
3. **RabbitMQ Management**: Queue depths, DLQ messages
4. **MongoDB**: GridFS collection size
