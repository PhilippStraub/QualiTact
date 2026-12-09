import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")
FUSEKI_ENDPOINT = os.getenv("FUSEKI_ENDPOINT")
FUSEKI_USER = os.getenv("FUSEKI_USER", "admin")
FUSEKI_PASSWORD = os.getenv("FUSEKI_PASSWORD", "admin")
QUEUE_NAMES_RAW = os.getenv("QUEUE_NAMES")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
GRAPH_URI = os.getenv("GRAPH_URI", "http://example.org/qualitact")

# Buffer Configuration (from score_csv_receptor reference implementation)
MAX_BUFFER_SIZE = int(os.getenv("MAX_BUFFER_SIZE", "5"))
BUFFER_TIMEOUT = int(os.getenv("BUFFER_TIMEOUT", "300"))  # 5 minutes
BUFFER_CLEANUP_INTERVAL = int(os.getenv("BUFFER_CLEANUP_INTERVAL", "30"))  # 30 seconds

# Retry Configuration
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
RETRY_DELAY_BASE = int(os.getenv("RETRY_DELAY_BASE", "5"))  # Base delay in seconds

# Validierung der kritischen Umgebungsvariablen
missing_vars = []

if not RABBITMQ_URL:
    missing_vars.append("RABBITMQ_URL")

if not FUSEKI_ENDPOINT:
    missing_vars.append("FUSEKI_ENDPOINT")

if not QUEUE_NAMES_RAW:
    missing_vars.append("QUEUE_NAMES")

if missing_vars:
    print(f"ERROR: Fehlende Umgebungsvariablen: {', '.join(missing_vars)}")
    print("Bitte setzen Sie die erforderlichen Umgebungsvariablen.")
    sys.exit(1)

# Queue-Namen verarbeiten
QUEUE_NAMES = [q.strip() for q in QUEUE_NAMES_RAW.split(",") if q.strip()]

# Dead Letter Exchange und Queues
DEAD_LETTER_EXCHANGE = "aggregator_dlx"

# Dead Letter Queue Namen (automatisch generiert basierend auf QUEUE_NAMES)
DEAD_LETTER_QUEUES = [f"{q}_dlq" for q in QUEUE_NAMES]

# DLQ Mapping für Input Queues
DLQ_MAPPING = {queue: f"{queue}_dlq" for queue in QUEUE_NAMES}

# Queue to expected part mapping
QUEUE_TO_PART_MAPPING = {
    "foundation_model_queue": 1,
    "qaXtac_model_queue": 3,
    "tacXtac_model_queue": 2
}

# Update Info Queue (for complementary_data_receptor)
UPDATE_INFO_QUEUE = "update_info_queue"
UPDATE_INFO_DLQ = "update_info_dlq"