import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# Input Queue
FOUNDATION_DATA_QUEUE = os.getenv("FOUNDATION_DATA_QUEUE", "foundation_data_queue")

# Output Queue
FOUNDATION_MODEL_QUEUE = os.getenv("FOUNDATION_MODEL_QUEUE", "foundation_model_queue")

# Dead Letter Queue
FOUNDATION_DATA_DLQ = os.getenv("FOUNDATION_DATA_DLQ", "foundation_data_dlq")
DEAD_LETTER_EXCHANGE = "foundation_dlx"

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

# Queue-Konfiguration als Dictionary für einfachen Zugriff
QUEUE_CONFIG = {
    "input": {
        "foundation": {
            "queue": FOUNDATION_DATA_QUEUE,
            "expected_update_part": 1,
            "output_queue": FOUNDATION_MODEL_QUEUE
        }
    }
}

# Liste aller Input-Queues
INPUT_QUEUES = [FOUNDATION_DATA_QUEUE]

# Liste aller Output-Queues
OUTPUT_QUEUES = [FOUNDATION_MODEL_QUEUE]

# Liste aller Dead Letter Queues
DEAD_LETTER_QUEUES = [FOUNDATION_DATA_DLQ]

# DLQ Mapping für Input Queues
DLQ_MAPPING = {
    FOUNDATION_DATA_QUEUE: FOUNDATION_DATA_DLQ
}
