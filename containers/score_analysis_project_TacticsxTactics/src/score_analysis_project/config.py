import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# Input Queue
TACXTAC_DATA_QUEUE = os.getenv("TACXTAC_DATA_QUEUE", "tacXtac_data_queue")

# Output Queues
TACXTAC_SCORE_QUEUE = os.getenv("TACXTAC_SCORE_QUEUE", "tacXtac_score_queue")
TACXTAC_SCORE_CSV_QUEUE = os.getenv("TACXTAC_SCORE_CSV_QUEUE", "tacXtac_score_csv_queue")

# Dead Letter Queue
TACXTAC_DATA_DLQ = os.getenv("TACXTAC_DATA_DLQ", "tacXtac_data_dlq")
DEAD_LETTER_EXCHANGE = "tacxtac_score_dlx"

# Analysis Parameters
MIN_SUPPORT_TACTIC = int(os.getenv("MIN_SUPPORT_TACTIC", "1"))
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
        "tacxtac": {
            "queue": TACXTAC_DATA_QUEUE,
            "expected_update_part": 2,
            "output_queue_json": TACXTAC_SCORE_QUEUE,
            "output_queue_csv": TACXTAC_SCORE_CSV_QUEUE
        }
    }
}

# Liste aller Input-Queues
INPUT_QUEUES = [TACXTAC_DATA_QUEUE]

# Output-Queues die wir PASSIV verbinden (werden von anderen Services erstellt)
OUTPUT_QUEUES_PASSIVE = [
    TACXTAC_SCORE_QUEUE,        # Erstellt von semantic-model-generator
    TACXTAC_SCORE_CSV_QUEUE     # Erstellt von score-csv-provider
]

# Output-Queues die wir SELBST erstellen
OUTPUT_QUEUES_CREATE = []  # Alle Output-Queues werden extern erstellt

# Alle Output-Queues
OUTPUT_QUEUES = OUTPUT_QUEUES_PASSIVE + OUTPUT_QUEUES_CREATE

# Liste aller Dead Letter Queues
DEAD_LETTER_QUEUES = [TACXTAC_DATA_DLQ]

# DLQ Mapping für Input Queues
DLQ_MAPPING = {
    TACXTAC_DATA_QUEUE: TACXTAC_DATA_DLQ
}

# Default weights as tuple for backward compatibility
DEFAULT_WEIGHTS = (DEFAULT_WEIGHT_LOGRR, DEFAULT_WEIGHT_PHI)
