import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# RabbitMQ Topic Configuration
STATUS_TOPIC_EXCHANGE = os.getenv("STATUS_TOPIC_EXCHANGE", "semantic_model.status")
STATUS_TOPIC_ROUTING_KEY = os.getenv("STATUS_TOPIC_ROUTING_KEY", "updates")
STATUS_QUEUE_NAME = os.getenv("STATUS_QUEUE_NAME", "status_manager_queue")

# Cache Configuration
MAX_CACHED_UPDATES = int(os.getenv("MAX_CACHED_UPDATES", "10"))

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Validierung der kritischen Umgebungsvariablen
missing_vars = []

if not RABBITMQ_URL:
    missing_vars.append("RABBITMQ_URL")

if missing_vars:
    print(f"ERROR: Fehlende Umgebungsvariablen: {', '.join(missing_vars)}")
    print("Bitte setzen Sie die erforderlichen Umgebungsvariablen.")
    sys.exit(1)
