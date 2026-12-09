# Foundational Semantic Model Generator

A RabbitMQ-based microservice that generates foundational semantic models (Turtle/TTL) from Excel classification data.

## Architecture

This service is part of a microservice ecosystem:
- **Input**: Receives Excel files via RabbitMQ queue (`foundation_data_queue`)
- **Processing**: Extracts Tactics and Quality Attributes from Excel files
- **Output**: Publishes TTL models to RabbitMQ queue (`foundation_model_queue`)
- **Error Handling**: Invalid messages are routed to Dead Letter Queue (`foundation_data_dlq`)

## Prerequisites

- **Docker & Docker Compose** installed on your system
- **RabbitMQ** (provided via docker-compose)

## Running with Docker Compose

1. **Navigate to the containers directory**
   ```powershell
   cd path\to\containers
   ```

2. **Build and start all services**
   ```powershell
   docker-compose up --build
   ```

3. **Check service health**
   ```powershell
   curl http://localhost:8002/health
   ```

## Environment Variables

The service is configured via environment variables (see docker-compose.yaml):

- `RABBITMQ_URL`: RabbitMQ connection URL (default: `amqp://admin:admin@rabbitmq:5672/`)
- `FOUNDATION_DATA_QUEUE`: Input queue name (default: `foundation_data_queue`)
- `FOUNDATION_MODEL_QUEUE`: Output queue name (default: `foundation_model_queue`)
- `FOUNDATION_DATA_DLQ`: Dead letter queue name (default: `foundation_data_dlq`)
- `LOG_LEVEL`: Logging level (default: `INFO`)

## Message Format

### Input Message (foundation_data_queue)

**Headers:**
- `update-id`: Unique identifier for the update
- `update-part`: Must be `1` (all other values → DLQ)

**Body (JSON):**
```json
{
  "tactics_file": "<base64-encoded-xlsx>",
  "qa_file": "<base64-encoded-xlsx>"
}
```

### Output Message (foundation_model_queue)

**Headers:**
- `update-id`: Copied from input message
- `update-part`: Copied from input message (`1`)
- `content-type`: `text/turtle`

**Body:** TTL/Turtle formatted semantic model

## Health Endpoint

The service exposes a health check endpoint at `http://localhost:8002/health`

**Response Example:**
```json
{
  "status": "ok",
  "rabbitmq": "connected",
  "generator": "initialized",
  "input_queues": ["foundation_data_queue"],
  "output_queues": ["foundation_model_queue"],
  "dead_letter_queues": ["foundation_data_dlq"]
}
```

## Development

For local development with live code reload:

1. **Install dependencies with Poetry**
   ```powershell
   cd foundational_semantic_model_generator
   poetry install
   ```

2. **Set environment variables**
   ```powershell
   $env:RABBITMQ_URL = "amqp://admin:admin@localhost:5672/"
   ```

3. **Run locally**
   ```powershell
   poetry run python -m foundational_semantic_model_generator.main
   ```

## Project Structure

```
foundational_semantic_model_generator/
├── src/
│   └── foundational_semantic_model_generator/
│       ├── main.py              # FastAPI application entry point
│       ├── generator.py         # RabbitMQ consumer/producer logic
│       ├── models.py            # RDF Triple data models
│       ├── config.py            # Environment variable configuration
│       ├── health.py            # Health check endpoint
│       └── logger.py            # Logging configuration
├── Dockerfile                   # Docker container definition
├── pyproject.toml               # Poetry dependencies
└── README.md                    # This file!
```

## Integration

This service integrates with:
- **RabbitMQ**: Message broker for input/output queues
- **semantic_model_aggregator**: Consumes output TTL models from `foundation_model_queue`

## Error Handling

- **Missing headers** (`update-id`, `update-part`): → DLQ
- **Invalid `update-part`** (not equal to 1): → DLQ
- **Invalid JSON body**: → DLQ
- **Missing Excel files** in body: → DLQ
- **Invalid base64 encoding**: → DLQ
- **Processing errors**: Logged, message requeued (up to RabbitMQ retry limit)

