import os
import sys

# Umgebungsvariablen lesen
RABBITMQ_URL = os.getenv("RABBITMQ_URL")

# Output Queues (alle werden von anderen Services erstellt - passive Verbindung)
FOUNDATION_DATA_QUEUE = os.getenv("FOUNDATION_DATA_QUEUE", "foundation_data_queue")
TACXTAC_DATA_QUEUE = os.getenv("TACXTAC_DATA_QUEUE", "tacXtac_data_queue")
QAXTAC_DATA_QUEUE = os.getenv("QAXTAC_DATA_QUEUE", "qaXtac_data_queue")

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

# Queue-Konfiguration mit update_part und erwarteten Dateien
QUEUE_CONFIG = {
    "foundation": {
        "queue": FOUNDATION_DATA_QUEUE,
        "update_part": 1,
        "files": {
            "qa_file": "quality-attribute-classification-overview.xlsx",
            "tactics_file": "tactic-classification-overview.xlsx"
        }
    },
    "tacxtac": {
        "queue": TACXTAC_DATA_QUEUE,
        "update_part": 2,
        "files": {
            "tactics_file": "data-tactics.xlsx"
        }
    },
    "qaxtac": {
        "queue": QAXTAC_DATA_QUEUE,
        "update_part": 3,
        "files": {
            "qa_file": "data-quality-attributes.xlsx",
            "tactics_file": "data-tactics.xlsx"
        }
    }
}

# Liste aller Output-Queues (alle passiv)
OUTPUT_QUEUES = [
    FOUNDATION_DATA_QUEUE,
    TACXTAC_DATA_QUEUE,
    QAXTAC_DATA_QUEUE
]

# Erwartete Dateinamen beim Upload
EXPECTED_FILES = {
    "quality-attribute-classification-overview.xlsx": "qa_classification",
    "tactic-classification-overview.xlsx": "tactic_classification",
    "data-quality-attributes.xlsx": "qa_data",
    "data-tactics.xlsx": "tactic_data"
}
