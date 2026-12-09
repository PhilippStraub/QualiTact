import os
import sys

# RabbitMQ Configuration
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# MongoDB Configuration
MONGODB_URL = os.getenv("MONGODB_URL")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE", "qualitact")

# Input Queues
QAXTAC_SCORE_CSV_QUEUE = os.getenv("QAXTAC_SCORE_CSV_QUEUE", "qaXtac_score_csv_queue")
TACXTAC_SCORE_CSV_QUEUE = os.getenv("TACXTAC_SCORE_CSV_QUEUE", "tacXtac_score_csv_queue")

# Dead Letter Queues
QAXTAC_SCORE_CSV_DLQ = os.getenv("QAXTAC_SCORE_CSV_DLQ", "qaXtac_score_csv_dlq")
TACXTAC_SCORE_CSV_DLQ = os.getenv("TACXTAC_SCORE_CSV_DLQ", "tacXtac_score_csv_dlq")

# Dead Letter Exchange
DEAD_LETTER_EXCHANGE = "csv_provider_dlx"

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Buffer Configuration
MAX_BUFFER_SIZE = int(os.getenv("MAX_BUFFER_SIZE", "5"))  # Max simultaneous update_ids
BUFFER_TIMEOUT = int(os.getenv("BUFFER_TIMEOUT", "300"))  # Timeout in seconds (default: 5 minutes)
BUFFER_CLEANUP_INTERVAL = int(os.getenv("BUFFER_CLEANUP_INTERVAL", "30"))  # Cleanup interval in seconds

# Retry Configuration
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))  # Max retry attempts before DLQ
RETRY_DELAY_BASE = int(os.getenv("RETRY_DELAY_BASE", "5"))  # Base delay in seconds for exponential backoff

# Validation of critical environment variables
missing_vars = []

if not RABBITMQ_URL:
    missing_vars.append("RABBITMQ_URL")

if not MONGODB_URL:
    missing_vars.append("MONGODB_URL")

if missing_vars:
    print(f"ERROR: Missing environment variables: {', '.join(missing_vars)}")
    print("Please set the required environment variables.")
    sys.exit(1)

# Queue Configuration
QUEUE_CONFIG = {
    "qaxtac": {
        "queue": QAXTAC_SCORE_CSV_QUEUE,
        "dlq": QAXTAC_SCORE_CSV_DLQ,
        "expected_update_part": 3,
        "filename_prefix": "qaXtac_scores"
    },
    "tacxtac": {
        "queue": TACXTAC_SCORE_CSV_QUEUE,
        "dlq": TACXTAC_SCORE_CSV_DLQ,
        "expected_update_part": 2,
        "filename_prefix": "tacXtac_scores"
    }
}

# List of all input queues
INPUT_QUEUES = [QAXTAC_SCORE_CSV_QUEUE, TACXTAC_SCORE_CSV_QUEUE]

# List of all dead letter queues
DEAD_LETTER_QUEUES = [QAXTAC_SCORE_CSV_DLQ, TACXTAC_SCORE_CSV_DLQ]

# DLQ Mapping for input queues
DLQ_MAPPING = {
    QAXTAC_SCORE_CSV_QUEUE: QAXTAC_SCORE_CSV_DLQ,
    TACXTAC_SCORE_CSV_QUEUE: TACXTAC_SCORE_CSV_DLQ
}
