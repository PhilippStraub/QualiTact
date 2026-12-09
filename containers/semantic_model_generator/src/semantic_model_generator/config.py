import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# Input Queues
QACTAC_SCORE_QUEUE = os.getenv("QACTAC_SCORE_QUEUE", "qaXtac_score_queue")
TACXTAC_SCORE_QUEUE = os.getenv("TACXTAC_SCORE_QUEUE", "tacXtac_score_queue")

# Output Queues
QACTAC_MODEL_QUEUE = os.getenv("QACTAC_MODEL_QUEUE", "qaXtac_model_queue")
TACXTAC_MODEL_QUEUE = os.getenv("TACXTAC_MODEL_QUEUE", "tacXtac_model_queue")

# Dead Letter Queues
QACTAC_SCORE_DLQ = os.getenv("QACTAC_SCORE_DLQ", "qaXtac_score_dlq")
TACXTAC_SCORE_DLQ = os.getenv("TACXTAC_SCORE_DLQ", "tacXtac_score_dlq")
DEAD_LETTER_EXCHANGE = "generator_dlx"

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
        "qaXtac": {
            "queue": QACTAC_SCORE_QUEUE,
            "expected_update_part": 3,
            "output_queue": QACTAC_MODEL_QUEUE
        },
        "tacXtac": {
            "queue": TACXTAC_SCORE_QUEUE,
            "expected_update_part": 2,
            "output_queue": TACXTAC_MODEL_QUEUE
        }
    }
}

# Liste aller Input-Queues
INPUT_QUEUES = [QACTAC_SCORE_QUEUE, TACXTAC_SCORE_QUEUE]

# Liste aller Output-Queues
OUTPUT_QUEUES = [QACTAC_MODEL_QUEUE, TACXTAC_MODEL_QUEUE]

# Liste aller Dead Letter Queues
DEAD_LETTER_QUEUES = [QACTAC_SCORE_DLQ, TACXTAC_SCORE_DLQ]

# DLQ Mapping für Input Queues
DLQ_MAPPING = {
    QACTAC_SCORE_QUEUE: QACTAC_SCORE_DLQ,
    TACXTAC_SCORE_QUEUE: TACXTAC_SCORE_DLQ
}
