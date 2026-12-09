import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# Input Queue
QAXTAC_DATA_QUEUE = os.getenv("QAXTAC_DATA_QUEUE", "qaXtac_data_queue")

# Output Queues
QAXTAC_SCORE_QUEUE = os.getenv("QAXTAC_SCORE_QUEUE", "qaXtac_score_queue")
QAXTAC_SCORE_CSV_QUEUE = os.getenv("QAXTAC_SCORE_CSV_QUEUE", "qaXtac_score_csv_queue")

# Dead Letter Queue
QAXTAC_DATA_DLQ = os.getenv("QAXTAC_DATA_DLQ", "qaXtac_data_dlq")
DEAD_LETTER_EXCHANGE = "qaxtac_score_dlx"

# Analysis Parameters (from main.py)
MIN_SUPPORT_TACTIC = int(os.getenv("MIN_SUPPORT_TACTIC", "1"))
MIN_SUPPORT_QA = int(os.getenv("MIN_SUPPORT_QA", "1"))
USE_PSEUDOCOUNT = os.getenv("USE_PSEUDOCOUNT", "False").lower() == "true"
PSEUDOCOUNT = float(os.getenv("PSEUDOCOUNT", "0.5"))
TANH_ALPHA = float(os.getenv("TANH_ALPHA", "0.5"))
CONFIDENCE_K = float(os.getenv("CONFIDENCE_K", "15"))
DEFAULT_WEIGHT_LOGRR = float(os.getenv("DEFAULT_WEIGHT_LOGRR", "0.5"))
DEFAULT_WEIGHT_PHI = float(os.getenv("DEFAULT_WEIGHT_PHI", "0.5"))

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
        "qaxtac": {
            "queue": QAXTAC_DATA_QUEUE,
            "expected_update_part": 3,
            "output_queue_json": QAXTAC_SCORE_QUEUE,
            "output_queue_csv": QAXTAC_SCORE_CSV_QUEUE
        }
    }
}

# Liste aller Input-Queues
INPUT_QUEUES = [QAXTAC_DATA_QUEUE]

# Output-Queues die wir PASSIV verbinden (werden von anderen Services erstellt)
OUTPUT_QUEUES_PASSIVE = [
    QAXTAC_SCORE_QUEUE,        # Erstellt von semantic-model-generator
    QAXTAC_SCORE_CSV_QUEUE     # Erstellt von score-csv-provider
]

# Output-Queues die wir SELBST erstellen
OUTPUT_QUEUES_CREATE = []  # Alle Output-Queues werden extern erstellt

# Alle Output-Queues
OUTPUT_QUEUES = OUTPUT_QUEUES_PASSIVE + OUTPUT_QUEUES_CREATE

# Liste aller Dead Letter Queues
DEAD_LETTER_QUEUES = [QAXTAC_DATA_DLQ]

# DLQ Mapping für Input Queues
DLQ_MAPPING = {
    QAXTAC_DATA_QUEUE: QAXTAC_DATA_DLQ
}

# Default weights as tuple for backward compatibility
DEFAULT_WEIGHTS = (DEFAULT_WEIGHT_LOGRR, DEFAULT_WEIGHT_PHI)
